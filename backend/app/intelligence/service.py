"""Project-bound observations, durable citations and explicit editorial decisions."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.calendar import service as calendar
from app.calendar.models import CalendarPlan
from app.calendar.schemas import Create
from app.calendar.schemas import Idea as Target
from app.library.service import check_product
from app.providers.catalog import Provider
from app.writing.service import timestamp

from .models import Evidence, Idea, Signal
from .schemas import (
    Brief,
    Decision,
    IdeaInfo,
    Observation,
    Overview,
    Proposal,
    Schedule,
    SignalInfo,
)


def selected(db: Session, product_id: int, body: Brief) -> list[Signal]:
    check_product(db, product_id)
    rows = db.scalars(
        select(Signal).where(Signal.product_id == product_id, Signal.id.in_(body.signal_ids))
    )
    signals = {s.id: s for s in rows}
    if len(signals) != len(body.signal_ids):
        raise HTTPException(404, "当前项目中找不到选中的情报，请刷新后再试。")
    if any(s.archived for s in signals.values()):
        raise HTTPException(409, "选中的情报已归档，请重新选择。")
    return [signals[i] for i in body.signal_ids]


def _template_exists(db: Session, product_id: int, body: Brief, proposals: list[Proposal]) -> bool:
    # Avoid recreating an entire batch the editor already processed. The same title
    # with different sources or a different audience is still a distinct idea.
    refs = defaultdict(list)
    rows = (
        select(Idea.id, Idea.topic, Evidence.signal_id)
        .join(Evidence)
        .where(
            Idea.product_id == product_id,
            Idea.model == "mock",
            Idea.audience == body.audience,
            Idea.channel == body.channel,
            Idea.kind == body.kind,
            Idea.topic.in_([p.topic for p in proposals]),
        )
        .order_by(Evidence.position)
    )
    for idea_id, topic, sid in db.execute(rows):
        refs[idea_id, topic].append(sid)
    existing = {(topic, tuple(ids)) for (_, topic), ids in refs.items()}
    return all((p.topic, tuple(p.signal_ids)) in existing for p in proposals)


def store(
    db: Session, product_id: int, body: Brief, proposals: list[Proposal], model: str
) -> list[int]:
    if model == "mock" and _template_exists(db, product_id, body, proposals):
        raise HTTPException(409, "同一组情报和要求已生成模板选题，请查看候选、收藏或已忽略。")
    now = timestamp()
    stored = []
    for item in proposals:
        if not set(item.signal_ids) <= set(body.signal_ids):
            raise HTTPException(422, "选题引用了未选中的情报。")
        row = Idea(
            product_id=product_id,
            model=model,
            created_at=now,
            **body.model_dump(exclude={"signal_ids"}),
            **item.model_dump(exclude={"signal_ids"}),
        )
        db.add(row)
        db.flush()
        stored.append(row.id)
        db.add_all(
            Evidence(idea_id=row.id, signal_id=sid, position=i)
            for i, sid in enumerate(item.signal_ids)
        )
    return stored


def overview(db: Session, product_id: int, provider: Provider) -> Overview:
    check_product(db, product_id)
    signals = db.scalars(
        select(Signal)
        .where(Signal.product_id == product_id)
        .order_by(Signal.observed_on.desc(), Signal.id.desc())
    )
    refs = defaultdict(list)
    for link in db.scalars(
        select(Evidence)
        .join(Idea)
        .join(Signal, Signal.id == Evidence.signal_id)
        .where(Idea.product_id == product_id, Signal.product_id == product_id)
        .order_by(Evidence.idea_id, Evidence.position)
    ):
        refs[link.idea_id].append(link.signal_id)
    ideas = []
    for row, plan in db.execute(
        select(Idea, CalendarPlan)
        .outerjoin(
            CalendarPlan,
            and_(
                CalendarPlan.id == Idea.plan_id,
                CalendarPlan.product_id == product_id,
                CalendarPlan.cancelled_at.is_(None),
            ),
        )
        .where(Idea.product_id == product_id)
        .order_by(Idea.id.desc())
    ):
        # Only an unchanged standalone topic may seed the writer's "attach to plan" action.
        same = plan and (plan.topic, plan.channel, plan.kind) == (row.topic, row.channel, row.kind)
        ideas.append(
            IdeaInfo(
                id=row.id,
                version=row.version,
                topic=row.topic,
                audience=row.audience,
                angle=row.angle,
                reason=row.reason,
                channel=row.channel,
                kind=row.kind,
                state=row.state,
                created_at=row.created_at,
                model=row.model,
                signal_ids=refs[row.id],
                plan_id=plan.id if plan else None,
                plan_version=plan.version if same else None,
                planned_at=plan.planned_at if plan else None,
            )
        )
    return Overview(
        signals=[SignalInfo.model_validate(s, from_attributes=True) for s in signals],
        ideas=ideas,
        provider=provider.public() if provider.enabled else None,
        now=timestamp()[:16],
    )


def record(db: Session, product_id: int, data: Observation) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    if data.observed_on > timestamp()[:10]:
        raise HTTPException(422, "观察日期不能晚于今天（北京时间）。")
    existing = db.scalar(select(Signal).filter_by(product_id=product_id, **data.model_dump()))
    if existing:
        message = "相同情报已归档，请从归档中恢复。" if existing.archived else "这条情报已经录入。"
        raise HTTPException(409, message)
    db.add(Signal(product_id=product_id, **data.model_dump()))
    db.commit()


def archive(db: Session, product_id: int, signal_id: int, archived: bool) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    signal = db.get(Signal, signal_id)
    if not signal or signal.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这条情报。")
    signal.archived = archived
    db.commit()


def editable_idea(db: Session, product_id: int, idea_id: int, version: int) -> Idea:
    """Validate a selection under the caller's write lock."""
    row = db.get(Idea, idea_id)
    if not row or row.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这条选题。")
    if row.version != version:
        raise HTTPException(409, "该选题已在别处更新，请刷新后重试。")
    if row.plan_id:
        plan = db.get(CalendarPlan, row.plan_id)
        if plan and not plan.cancelled_at:
            raise HTTPException(409, "选题已有排期，请先在内容日历中核对。")
    return row


def stage_idea(db: Session, row: Idea, planned_at: str, note: str) -> CalendarPlan:
    if row.state == "dismissed":
        raise HTTPException(409, "请先将该选题移回候选。")
    target = Target(topic=row.topic, channel=row.channel, kind=row.kind)
    details = Create(planned_at=planned_at, target=target, note=note)
    plan = calendar.stage(db, row.product_id, details, None)
    db.flush()
    row.plan_id = plan.id
    row.state = "saved"
    row.version += 1
    return plan


def decide(db: Session, product_id: int, idea_id: int, body: Decision | Schedule) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    row = editable_idea(db, product_id, idea_id, body.version)
    if isinstance(body, Decision):
        row.state = body.state
        row.version += 1
    else:
        note = f"市场情报选题 #{row.id} · {row.audience}\n{row.angle}"[:300]
        stage_idea(db, row, body.planned_at, note)
    db.commit()
