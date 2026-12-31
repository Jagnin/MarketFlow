"""Link local calendar slots and unplanned publication records without editing either."""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.calendar import read as calendar
from app.calendar import service as scheduling
from app.calendar.schemas import Create, Idea
from app.intelligence import service as intelligence
from app.review.models import Revision
from app.writing.service import BEIJING

from .models import Campaign, PlanLink, RecordLink
from .schemas import Desk, IdeaChoice, PlanChoice, RecordChoice, Schedule
from .service import current, saved


def _scope(row: Campaign, when: str, channel: str) -> None:
    if channel not in row.channels or not row.start_on <= when[:10] <= row.end_on:
        raise HTTPException(422, "日期或平台不在活动范围内，请先核对活动设置。")


def schedule(db: Session, product_id: int, campaign_id: int, body: Schedule) -> Desk:
    target = body.target
    if isinstance(target, IdeaChoice):
        db.execute(text("BEGIN IMMEDIATE"))
        row = current(db, product_id, campaign_id, body)
        idea = intelligence.editable_idea(db, product_id, target.idea_id, target.idea_version)
        _scope(row, body.planned_at, idea.channel)
        plan = intelligence.stage_idea(db, idea, body.planned_at, body.note)
    else:
        revision_id = scheduling.lock_target(db, product_id, target)
        row = current(db, product_id, campaign_id, body)
        channel = (
            target.channel if isinstance(target, Idea) else db.get(Revision, revision_id).channel
        )
        _scope(row, body.planned_at, channel)
        payload = Create(planned_at=body.planned_at, note=body.note, target=target)
        plan = scheduling.stage(db, product_id, payload, revision_id)
        db.flush()
    db.add(PlanLink(campaign_id=row.id, plan_id=plan.id))
    return saved(db, row)


def link(
    db: Session,
    product_id: int,
    campaign_id: int,
    body: PlanChoice | RecordChoice,
    *,
    detach: bool = False,
) -> Desk:
    db.execute(text("BEGIN IMMEDIATE"))
    row = current(db, product_id, campaign_id, body)
    agenda = calendar.overview(db, product_id)
    if isinstance(body, PlanChoice):
        plan = next((p for p in agenda.plans if p.id == body.plan_id), None)
        if not plan:
            raise HTTPException(404, "当前项目中找不到有效排期。")
        if plan.version != body.plan_version:
            raise HTTPException(409, "排期已变更，请刷新后核对。")
        existing = db.get(PlanLink, plan.id)
        proposed = PlanLink(campaign_id=row.id, plan_id=plan.id)
        when, channel = plan.planned_at, plan.channel
    else:
        record = next((r for r in agenda.records if r.id == body.record_id), None)
        if not record:
            raise HTTPException(404, "当前项目中找不到有效发布记录。")
        if any(p.record_id == record.id for p in agenda.plans):
            raise HTTPException(409, "这条发布记录已有排期，请通过排期关联。")
        existing = db.get(RecordLink, record.id)
        proposed = RecordLink(campaign_id=row.id, record_id=record.id)
        stamp = datetime.fromisoformat(record.created_at)
        when = (stamp.astimezone(BEIJING) if stamp.tzinfo else stamp).date().isoformat()
        channel = record.channel
    if detach:
        if not existing or existing.campaign_id != row.id:
            raise HTTPException(409, "这条记录未关联当前活动，请刷新后核对。")
        db.delete(existing)
    else:
        if existing:
            raise HTTPException(409, "这条记录已归属活动，请先解除原关联。")
        _scope(row, when, channel)
        db.add(proposed)
    return saved(db, row)
