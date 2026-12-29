"""Replay-safe job submission at existing generation endpoints."""

import hashlib
import json
from collections.abc import Callable
from uuid import UUID

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.events.catalog import job_source
from app.library.service import check_product
from app.system.preferences import load_base, snapshot

from .models import Job
from .runtime import Work, Workers
from .state import ACTIVE, can_retry, now, record


def background(request: Request) -> bool:
    return "x-marketflow-job" in request.headers


def public(job: Job, workers: Workers) -> dict:
    preview = job.kind in ("image", "plan")
    available = job.status in ("succeeded", "partial") and (
        workers.preview(job.id) is not None if preview else bool(job.draft_ids)
    )
    message = job.message
    if preview and job.status == "succeeded" and not available:
        message = "临时预览已释放或服务已重启，原稿未自动修改。"
    return {
        "id": job.id,
        "product_id": job.product_id,
        "kind": job.kind,
        "status": job.status,
        "message": message,
        "run_id": job.run_id,
        "revision": job.revision,
        "draft_ids": job.draft_ids,
        "completed": job.completed,
        "total": job.total,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "result_available": available,
        "retryable": can_retry(job),
    }


def current_settings(db: Session, original: Settings, reload: bool) -> Settings:
    settings = snapshot(db, load_base(original, reload)).effective
    if not settings.matches(original):
        raise HTTPException(409, "配置已变化，请重新确认。")
    return settings


def submit(
    request: Request,
    db: Session,
    product: int,
    body: BaseModel | None,
    prepare: Callable[[], Work],
    *,
    parent: Job | None = None,
) -> JSONResponse:
    try:
        key = str(UUID(request.headers.get("x-marketflow-job", "")))
    except ValueError:
        raise HTTPException(422, "任务需要有效的请求编号。") from None
    canonical = json.dumps(
        [request.url.path, body.model_dump(mode="json") if body else None], sort_keys=True
    )
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    workers: Workers = request.app.state.jobs
    # Serialize only the short admission step. Check replays before consuming
    # one-use paid tickets. No network calls or inference inside this block.
    with workers.submit_lock:
        check_product(db, product)
        existing = db.scalar(select(Job).where(Job.product_id == product, Job.request_key == key))
        if existing:
            if existing.fingerprint != fingerprint:
                raise HTTPException(409, "请求编号已用于其他内容。")
            return JSONResponse(public(existing, workers), status_code=202)
        active = db.scalar(
            select(Job.id)
            .where(
                Job.product_id == product, Job.fingerprint == fingerprint, Job.status.in_(ACTIVE)
            )
            .limit(1)
        )
        if active is not None:
            raise HTTPException(409, f"相同请求已在任务中心排队或执行（#{active}），请勿重复提交。")
        if parent:
            db.refresh(parent)
            if not can_retry(parent):
                raise HTTPException(409, "只可重试尚未生成稿件的本机模板任务，每次限一次。")
        if not workers.capacity.acquire(blocking=False):
            raise HTTPException(429, "本机任务队列已满，请稍后再试。")
        scheduled = False
        try:
            work = prepare()
            work.trace_id = request.state.trace_id
            job = Job(
                product_id=product,
                request_key=key,
                fingerprint=fingerprint,
                kind=work.kind,
                total=work.total,
                run_id=work.run_id,
                revision=work.revision,
                selection=work.selection,
                created_at=now(),
            )
            record(job, "queued", "已加入本机队列。")
            db.add(job)
            db.flush()
            if parent:
                parent.retried_by = job.id
                parent.selection = None
            db.commit()
            try:
                workers.schedule(job.id, work)
                scheduled = True
            except RuntimeError:
                # The record was already committed. Leave a recoverable terminal
                # state even if the executor could not accept the work.
                db.execute(text("BEGIN IMMEDIATE"))
                db.refresh(job)
                if job.status == "queued":
                    record(job, "failed", "本机工作线程未能启动，未执行任务。请检查服务状态。")
                    db.commit()
                    workers.journal.emit(
                        job_source(work.kind), "job_failed", trace_id=work.trace_id, job_id=job.id
                    )
        finally:
            if not scheduled:
                workers.capacity.release()
    return JSONResponse(public(job, workers), status_code=202)
