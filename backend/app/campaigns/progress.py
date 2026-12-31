"""Derive campaign progress from linked calendar slots and the local publication ledger."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, load_only

from app.calendar.models import CalendarPlan
from app.calendar.read import _manuscripts
from app.publishing.models import Simulation
from app.review.models import Revision, RevisionImage
from app.review.read import STATES
from app.writing.service import BEIJING

from .models import Campaign, PlanLink, RecordLink
from .schemas import Metrics, PlanItem, Platform, Progress


def _linked(db: Session, product_id: int, ids: list[int]):
    # Separate unbound topics from manuscript rows. A slot that has since been
    # attached to a revision must appear exactly once, using that revision's data.
    topics = (
        select(PlanLink.campaign_id, CalendarPlan)
        .join(CalendarPlan, CalendarPlan.id == PlanLink.plan_id)
        .where(
            PlanLink.campaign_id.in_(ids),
            CalendarPlan.product_id == product_id,
            CalendarPlan.cancelled_at.is_(None),
            CalendarPlan.revision_id.is_(None),
        )
        .options(
            load_only(
                CalendarPlan.id,
                CalendarPlan.version,
                CalendarPlan.planned_at,
                CalendarPlan.topic,
                CalendarPlan.channel,
                CalendarPlan.kind,
            )
        )
    )
    for owner, plan in db.execute(topics):
        yield owner, plan, None

    pages = (
        select(func.count())
        .select_from(RevisionImage)
        .where(RevisionImage.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    # Calendar already scopes both source documents and accounts, joins the last
    # review event and keeps only active records for each *specific* revision.
    # A direct link is only eligible in the absence of a live calendar slot.
    owner = func.coalesce(PlanLink.campaign_id, RecordLink.campaign_id)
    manuscripts = (
        _manuscripts(product_id)
        .outerjoin(PlanLink, PlanLink.plan_id == CalendarPlan.id)
        .outerjoin(
            RecordLink, and_(CalendarPlan.id.is_(None), RecordLink.record_id == Simulation.id)
        )
        .add_columns(
            owner.label("owner"), Revision.cover_id, pages.label("pages"), Simulation.metrics
        )
        .where(owner.in_(ids))
        .options(load_only(CalendarPlan.id, CalendarPlan.version, CalendarPlan.planned_at))
    )
    for row in db.execute(manuscripts):
        yield row.owner, row.CalendarPlan, row


def _status(row):
    if row is None:
        return "topic"
    if row.record_id is not None:
        return "manual" if row.manual else "simulated"
    if not row.current:
        return "outdated"
    return STATES[row.action] if row.action else "draft"


def _item(campaign: Campaign, plan: CalendarPlan | None, row, now: str) -> PlanItem:
    planned = plan.planned_at if plan else None
    published = None
    if row and row.created_at:
        stamp = datetime.fromisoformat(row.created_at)
        if stamp.tzinfo:
            stamp = stamp.astimezone(BEIJING)
        published = stamp.strftime("%Y-%m-%dT%H:%M")
    channel = row.channel if row else plan.channel
    outside = channel not in campaign.channels or any(
        not campaign.start_on <= date[:10] <= campaign.end_on
        for date in (planned, published)
        if date
    )
    return PlanItem(
        plan_id=plan.id if plan else None,
        version=plan.version if plan else None,
        planned_at=planned,
        topic=(row.title or row.topic) if row else plan.topic,
        channel=channel,
        kind=row.kind if row else plan.kind,
        run_id=row.run_id if row else None,
        revision=row.number if row else None,
        record_id=row.record_id if row else None,
        published_at=published,
        images=int(row.cover_id is not None) + row.pages if row else 0,
        status=_status(row),
        overdue=planned is not None and planned < now and published is None,
        outside=outside,
    )


def _metrics(samples: list[dict]) -> Metrics:
    # Sum only reported fields. Keep explicit zeros and serialize exact totals,
    # including sums larger than JavaScript's safe integer range.
    totals = defaultdict(int)
    for sample in samples:
        for key, value in sample.items():
            if value is not None:
                totals[key] += value

    def total(key: str) -> str | None:
        return str(totals[key]) if key in totals else None

    return Metrics(
        views=total("views"),
        likes=total("likes"),
        comments=total("comments"),
        saves=total("saves"),
        view_samples=sum(sample.get("views") is not None for sample in samples),
    )


def _summary(campaign: Campaign, rows: list[tuple[PlanItem, dict | None]]) -> Progress:
    # Dated slots first, followed by directly linked records, newest ID first.
    def order(pair):
        item, _ = pair
        if item.plan_id is not None:
            return 0, item.planned_at, item.plan_id
        return 1, "", -(item.record_id or 0)

    rows.sort(key=order)
    groups = {channel: [] for channel in campaign.channels}
    samples = defaultdict(list)
    for item, values in rows:
        groups.setdefault(item.channel, []).append(item)
        if item.status == "manual" and values:
            samples[item.channel].append(values)
    platforms = [
        Platform(
            channel=channel,
            planned=sum(item.plan_id is not None for item in group),
            manual=sum(item.status == "manual" for item in group),
            simulated=sum(item.status == "simulated" for item in group),
            metrics=_metrics(samples[channel]),
        )
        for channel, group in groups.items()
    ]
    items = [item for item, _ in rows]
    return Progress(
        items=items,
        manual=sum(p.manual for p in platforms),
        simulated=sum(p.simulated for p in platforms),
        overdue=sum(item.overdue for item in items),
        images=sum(item.images for item in items),
        platforms=platforms,
        totals=_metrics([sample for group in samples.values() for sample in group]),
    )


def progress(
    db: Session, product_id: int, campaigns: list[Campaign], now: str
) -> dict[int, Progress]:
    selected = {c.id: c for c in campaigns if c.product_id == product_id}
    if not selected:
        return {}
    rows = defaultdict(list)
    for owner, plan, row in _linked(db, product_id, list(selected)):
        item = _item(selected[owner], plan, row, now)
        rows[owner].append((item, row.metrics if row else None))
    return {key: _summary(c, rows[key]) for key, c in selected.items()}
