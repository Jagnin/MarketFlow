"""Edit calendar plans only. Publication and approval are read-only constraints."""

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.library.service import check_product
from app.publishing.models import Simulation
from app.review.service import lock_current
from app.writing.service import timestamp

from .models import CalendarPlan
from .read import overview
from .schemas import Cancel, Change, Create, Idea, Linked, Overview


def _unpublished(db: Session, revision_id: int | None) -> None:
    if revision_id is not None and db.scalar(
        select(Simulation.id).where(
            Simulation.revision_id == revision_id, Simulation.undone_at.is_(None)
        )
    ):
        raise HTTPException(409, "该稿件版本已有发布记录，不能新增、修改或取消排期。")


def _editable(db: Session, product_id: int, plan_id: int, version: int) -> CalendarPlan:
    plan = db.get(CalendarPlan, plan_id)
    if plan is None or plan.product_id != product_id:
        raise HTTPException(404, "当前项目中没有这条排期。")
    if plan.cancelled_at or plan.version != version:
        raise HTTPException(409, "排期已变化或已取消，请刷新后确认。")
    _unpublished(db, plan.revision_id)
    return plan


def lock_target(db: Session, product_id: int, target: Linked | Idea) -> int | None:
    if isinstance(target, Linked):
        # lock_current acquires BEGIN IMMEDIATE before checking the product,
        # exact revision and review event shown in the picker.
        _, revision, _ = lock_current(db, product_id, target.run_id, target)
        _unpublished(db, revision.id)
        return revision.id
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    return None


def _saved(db: Session, product_id: int) -> Overview:
    db.flush()
    result = overview(db, product_id)
    db.commit()
    return result


def schedule(db: Session, product_id: int, body: Create, plan_id: int | None = None) -> Overview:
    revision_id = lock_target(db, product_id, body.target)
    stage(db, product_id, body, revision_id, plan_id)
    return _saved(db, product_id)


def stage(
    db: Session, product_id: int, body: Create, revision_id: int | None, plan_id: int | None = None
) -> CalendarPlan:
    """Add a validated calendar target under the caller's existing write lock."""
    duplicate = select(CalendarPlan.id).where(
        CalendarPlan.product_id == product_id, CalendarPlan.cancelled_at.is_(None)
    )
    if plan_id is None:
        plan = CalendarPlan(product_id=product_id, version=1)
    else:
        if not isinstance(body, Change):
            raise HTTPException(422, "请提供要修改的排期版本。")
        plan = _editable(db, product_id, plan_id, body.version)
        duplicate = duplicate.where(CalendarPlan.id != plan_id)

    idea = body.target if isinstance(body.target, Idea) else None
    if idea:
        duplicate = duplicate.where(
            CalendarPlan.revision_id.is_(None),
            CalendarPlan.planned_at == body.planned_at,
            CalendarPlan.topic == idea.topic,
            CalendarPlan.channel == idea.channel,
            CalendarPlan.kind == idea.kind,
        )
    else:
        duplicate = duplicate.where(CalendarPlan.revision_id == revision_id)
    if db.scalar(duplicate):
        raise HTTPException(409, "该时刻已有相同选题。" if idea else "该稿件版本已有排期。")

    if plan_id is not None:
        plan.version += 1
    plan.planned_at = body.planned_at
    plan.note = body.note
    plan.revision_id = revision_id
    plan.topic = idea.topic if idea else None
    plan.channel = idea.channel if idea else None
    plan.kind = idea.kind if idea else None
    db.add(plan)
    return plan


def cancel(db: Session, product_id: int, plan_id: int, body: Cancel) -> Overview:
    db.execute(text("BEGIN IMMEDIATE"))
    plan = _editable(db, product_id, plan_id, body.version)
    plan.cancelled_at = timestamp()
    plan.version += 1
    return _saved(db, product_id)
