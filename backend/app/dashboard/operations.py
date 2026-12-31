"""Product-scoped summaries for the dashboard. The caller owns the read transaction."""

from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.intelligence.models import IntelCharge
from app.jobs.models import Job
from app.jobs.state import ACTIVE
from app.library.models import Document, Version
from app.planning.models import PlanCharge
from app.review.models import ReviewEvent, Revision
from app.review.read import STATES
from app.writing.models import DraftRun
from app.writing.service import BEIJING


class ProductionDay(BaseModel):
    day: str
    drafts: int


class ReviewCounts(BaseModel):
    draft: int
    pending: int
    approved: int
    returned: int  # A subset of drafts, not a fourth stage.


class JobCounts(BaseModel):
    queued: int = 0
    running: int = 0
    cancelling: int = 0
    succeeded: int = 0
    failed: int = 0
    partial: int = 0
    interrupted: int = 0
    cancelled: int = 0


class Cost(BaseModel):
    kind: Literal["writing", "plan", "intelligence", "briefing"]
    estimated_micro: int
    held_micro: int


class Operations(BaseModel):
    production: list[ProductionDay]
    review: ReviewCounts
    jobs: JobCounts
    costs: list[Cost]


def _content(db: Session, product_id: int, start: date, stop: date):
    # Match the workbench's latest revision and event, without loading any manuscript.
    revision_id = (
        select(func.max(Revision.id))
        .where(Revision.run_id == DraftRun.id)
        .correlate(DraftRun)
        .scalar_subquery()
    )
    event_id = (
        select(func.max(ReviewEvent.id))
        .where(ReviewEvent.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    # Older drafts still count towards the current queue. Collapse them into one
    # group per action rather than returning the entire production history.
    created = DraftRun.created_at
    day = case(
        (
            and_(created >= start.isoformat(), created < stop.isoformat()),
            func.substr(created, 1, 10),
        )
    )
    query = (
        select(day, ReviewEvent.action, func.count())
        .select_from(DraftRun)
        .join(Revision, Revision.id == revision_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .outerjoin(ReviewEvent, ReviewEvent.id == event_id)
        .where(Document.product_id == product_id, DraftRun.state == "draft")
        .group_by(day, ReviewEvent.action)
    )
    daily = Counter()
    stages = Counter()
    for created_day, action, count in db.execute(query):
        if created_day:
            daily[created_day] += count
        stages[STATES[action] if action else "draft"] += count
        if action == "return":
            stages["returned"] += count

    dates = ((start + timedelta(days=i)).isoformat() for i in range((stop - start).days))
    return [ProductionDay(day=d, drafts=daily[d]) for d in dates], ReviewCounts(
        draft=stages["draft"],
        pending=stages["pending"],
        approved=stages["approved"],
        returned=stages["returned"],
    )


def _jobs(db: Session, product_id: int, start: date, stop: date) -> JobCounts:
    # Jobs are persisted in UTC, unlike draft and charge timestamps in Beijing time.
    def utc_boundary(day: date) -> str:
        return datetime.combine(day, time.min, BEIJING).astimezone(UTC).isoformat()

    created = and_(Job.created_at >= utc_boundary(start), Job.created_at < utc_boundary(stop))
    query = (
        select(Job.status, func.count())
        .where(Job.product_id == product_id, or_(Job.status.in_(ACTIVE), created))
        .group_by(Job.status)
    )
    return JobCounts(**dict(db.execute(query).all()))


def _costs(db: Session, product_id: int, start: date, stop: date) -> list[Cost]:
    # A failed call with a usage receipt is still chargeable. A missing receipt
    # keeps the reservation separate, just like the monthly budget calculation.
    rows = []
    for kind, charge in (
        ("writing", DraftRun),
        ("plan", PlanCharge),
        ("intelligence", IntelCharge),
        ("briefing", IntelCharge),
    ):
        total = func.sum(charge.cost_micro)
        query = select(
            total.filter(charge.input_tokens.is_not(None)),
            total.filter(charge.input_tokens.is_(None)),
        ).select_from(charge)
        if charge is IntelCharge:
            query = query.where(IntelCharge.product_id == product_id, IntelCharge.kind == kind)
        else:
            if charge is PlanCharge:
                query = query.join(Revision)
            else:
                query = query.where(DraftRun.state != "skipped")
            query = query.join(Version).join(Document).where(Document.product_id == product_id)
        estimated, held = db.execute(
            query.where(
                charge.model != "mock",
                charge.created_at >= start.isoformat(),
                charge.created_at < stop.isoformat(),
            )
        ).one()
        if estimated is not None or held is not None:
            rows.append(Cost(kind=kind, estimated_micro=estimated or 0, held_micro=held or 0))
    return rows


def operations(db: Session, product_id: int, start: date, end: date) -> Operations:
    """Both dates are inclusive. Convert to a half-open interval for timestamps."""
    stop = end + timedelta(days=1)
    production, review = _content(db, product_id, start, stop)
    return Operations(
        production=production,
        review=review,
        jobs=_jobs(db, product_id, start, stop),
        costs=_costs(db, product_id, start, stop),
    )
