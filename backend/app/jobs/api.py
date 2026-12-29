"""Product-scoped status, cooperative cancellation and retrieval of local results."""

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.orm import undefer

from app.db import Database
from app.events.catalog import job_source
from app.library.service import check_product
from app.writing import service
from app.writing.models import DraftRun
from app.writing.schemas import Batch, BatchResult, PositiveID, Selection

from . import writing
from .models import Job
from .state import ACTIVE, get_job, record
from .submission import public, submit

router = APIRouter(prefix="/api/products/{product_id}/jobs")


@router.get("")
def jobs(request: Request, product_id: PositiveID, db: Database):
    check_product(db, product_id)
    # A single snapshot avoids listing a finishing job twice.
    history = (
        select(Job.id)
        .where(Job.product_id == product_id, Job.status.not_in(ACTIVE))
        .order_by(Job.id.desc())
        .limit(100)
    )
    recent = (
        select(Job)
        .options(undefer(Job.selection))
        .where(Job.product_id == product_id, Job.status.in_(ACTIVE) | Job.id.in_(history))
        .order_by(Job.status.in_(ACTIVE).desc(), Job.id.desc())
    )
    rows = list(db.scalars(recent))
    # Project just the labels we display, in one product-scoped query. Never
    # duplicate prompts, source excerpts or draft bodies in the task journal.
    ids = {key for job in rows for key in (job.draft_ids or [job.run_id]) if key}
    labels = {}
    if ids:
        brief = DraftRun.brief
        fields = (
            service.drafts_for(product_id)
            .where(DraftRun.id.in_(ids))
            .with_only_columns(
                DraftRun.id,
                brief["topic"].as_string(),
                brief["channel"].as_string(),
                brief["kind"].as_string(),
            )
        )
        labels = {
            key: (topic, f"{channel} · {kind}") for key, topic, channel, kind in db.execute(fields)
        }
    result = []
    for job in rows:
        item = public(job, request.app.state.jobs)
        targets = {key: labels[key][1] for key in job.draft_ids or [job.run_id] if key in labels}
        if targets:
            item.update(topic=labels[next(iter(targets))][0], targets=targets)
        elif job.selection:
            item["topic"] = job.selection.get("topic")
        result.append(item)
    return {"jobs": result}


@router.get("/{job_id}")
def detail(request: Request, product_id: PositiveID, job_id: PositiveID, db: Database):
    db.execute(text("BEGIN"))
    job = get_job(db, product_id, job_id)
    return public(job, request.app.state.jobs) | {"events": job.events}


@router.post("/{job_id}/cancel")
def cancel(request: Request, product_id: PositiveID, job_id: PositiveID, db: Database):
    db.execute(text("BEGIN IMMEDIATE"))
    job = get_job(db, product_id, job_id)
    queued = job.status == "queued"
    if queued:
        record(job, "cancelled", "已从队列取消，未执行。")
    elif job.status == "running":
        record(job, "cancelling", "正在停止后续步骤，已开始的步骤可能仍会完成。")
    db.commit()
    if queued:
        trace = request.app.state.jobs.withdraw(job.id)
        request.app.state.journal.emit(
            job_source(job.kind),
            "job_cancelled",
            trace_id=trace or request.state.trace_id,
            job_id=job.id,
        )
    return public(job, request.app.state.jobs)


@router.post("/{job_id}/retry")
def retry(request: Request, product_id: PositiveID, job_id: PositiveID, db: Database):
    original = get_job(db, product_id, job_id)

    def prepare():
        schema = Batch if original.total > 1 else Selection
        return writing.template(db, product_id, schema.model_validate(original.selection))

    return submit(request, db, product_id, None, prepare, parent=original)


@router.get("/{job_id}/result")
def result(request: Request, product_id: PositiveID, job_id: PositiveID, db: Database):
    job = get_job(db, product_id, job_id)
    if job.status not in ("succeeded", "partial"):
        raise HTTPException(409, "当前任务还没有可用结果。")
    if job.kind in ("image", "plan"):
        preview = request.app.state.jobs.preview(job.id)
        if preview is None:
            raise HTTPException(410, "临时预览已释放。请核对任务记录，未自动重试。")
        return preview
    runs = db.scalars(
        service.drafts_for(product_id)
        .where(DraftRun.id.in_(job.draft_ids))
        .options(undefer(DraftRun.body))
    )
    indexed = {run.id: run for run in runs}
    if not indexed or len(indexed) != len(job.draft_ids):
        raise HTTPException(409, "任务结果不完整，请核对已保存的草稿。")
    drafts = [service.detail(db, indexed[key]) for key in job.draft_ids]
    if job.total == 1:
        return drafts[0]
    return BatchResult(
        drafts=drafts,
        skipped=job.skipped,
        error=job.message if job.status == "partial" else "",
    )
