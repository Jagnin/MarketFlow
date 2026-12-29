"""Durable job transitions. Draft progress shares the transaction that saves each draft."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.system.preferences import billing_changed
from app.writing.confirmations import Prepared
from app.writing.models import DraftRun

from .models import Job

ACTIVE = ("queued", "running", "cancelling")


def now() -> str:
    return datetime.now(UTC).isoformat()


def get_job(db: Session, product: int, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job or job.product_id != product:
        raise HTTPException(404, "找不到当前产品的任务。")
    return job


def record(job: Job, status: str, message: str) -> None:
    at = now()
    job.status = status
    job.message = message
    job.events = [*(job.events or []), {"at": at, "status": status, "message": message}]
    if status == "running" and not job.started_at:
        job.started_at = at
    if status not in ACTIVE:
        job.finished_at = at
        if status == "succeeded":
            job.selection = None


def can_retry(job: Job) -> bool:
    return (
        job.kind == "template"
        and job.status in ("failed", "cancelled", "interrupted")
        and not job.draft_ids
        and not job.retried_by
        and job.selection is not None
    )


def reserved(db: Session, job_id: int, runs: list[DraftRun]) -> None:
    job = db.get(Job, job_id, populate_existing=True)
    job.reserved_ids = [r.id for r in runs]


class Cancelled(Exception):
    """Stopped before dispatch, without an outbound request."""


def dispatch_plan(db: Session, job_id: int) -> None:
    # Called under the same writer lock as the plan charge reservation.
    job = db.get(Job, job_id, populate_existing=True)
    if job.status != "running":
        raise Cancelled
    job.sent = 1
    record(job, "running", "正在请求图文策划。")


def dispatch(
    db: Session,
    job_id: int | None,
    runs: list[DraftRun],
    index: int,
    settings: Settings,
    item: Prepared,
    *,
    overrun: bool = False,
) -> str | None:
    """Atomically decide whether the next paid request can start."""
    db.execute(text("BEGIN IMMEDIATE"))
    job = db.get(Job, job_id, populate_existing=True) if job_id else None
    changed = billing_changed(db, settings)
    prompt_changed = item.changed(db)
    if overrun or changed or prompt_changed or (job and job.status != "running"):
        for remaining in runs[index:]:
            remaining.state = "skipped"
            remaining.cost_micro = 0
        db.commit()
        if overrun:
            return "用量回执超过本次预留，已停止后续写稿。请先核对费率和服务商账单。"
        if prompt_changed:
            return "提示词已变化，请重新预览并确认。"
        return "模型或预算已调整，请重新预览并确认。" if changed else "已停止后续写稿。"
    if job:
        job.sent = index + 1
        record(job, "running", f"正在请求第 {job.sent}/{job.total} 份文稿。")
    db.commit()
    return None


def saved(db: Session, job_id: int, runs: list[DraftRun]) -> None:
    # Flush first to reserve SQLite's writer slot, then refresh any concurrent cancel.
    db.flush()
    job = db.get(Job, job_id, populate_existing=True)
    job.draft_ids = [*job.draft_ids, *(r.id for r in runs)]
    job.completed = len(job.draft_ids)
    record(job, job.status, f"已保存 {job.completed}/{job.total} 份草稿。")


def settle(db: Session, job: Job, status: str, message: str) -> None:
    """Reconcile only our own reservations, even after an abrupt process exit."""
    if job.kind == "writing":
        runs = {
            r.id: r for r in db.scalars(select(DraftRun).where(DraftRun.id.in_(job.reserved_ids)))
        }
        for index, key in enumerate(job.reserved_ids):
            run = runs[key]
            if run.state == "pending":
                if index < job.sent:
                    run.state = "failed"  # No receipt. Preserve the conservative reservation.
                else:
                    run.state = "skipped"
                    run.cost_micro = 0
        job.skipped = sum(r.state == "skipped" for r in runs.values())
    if job.draft_ids:
        if len(job.draft_ids) == job.total:
            status, message = "succeeded", f"已保存 {job.total} 份草稿，等待人工审核。"
            if job.status == "cancelling":
                message = "取消前已开始的操作已完成。" + message
        else:
            status = "partial"
    if status == "succeeded":
        job.completed = job.total
    record(job, status, message)


def recover(db: Session) -> list[tuple[int, str, str]]:
    db.execute(text("BEGIN IMMEDIATE"))
    recovered = []
    for job in db.scalars(select(Job).where(Job.status.in_(ACTIVE))):
        message = "上次运行中断，未自动重试。"
        if job.kind in ("writing", "plan"):
            message += "请先核对已保存的稿件和模型账单。"
        settle(db, job, "interrupted", message)
        recovered.append((job.id, job.kind, job.status))
    db.commit()
    return recovered
