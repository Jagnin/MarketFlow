"""Read plans, latest drafts and all active publication records in one local snapshot."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.accounts.models import Account
from app.campaigns.models import Campaign, PlanLink
from app.library.models import Document, Version
from app.publishing.models import Simulation
from app.review.models import ReviewEvent, Revision
from app.review.read import STATES
from app.writing.models import DraftRun
from app.writing.service import timestamp

from .models import CalendarPlan
from .schemas import Draft, Overview, Plan, Record


def _manuscripts(product_id: int):
    sibling = aliased(Revision)
    latest = Revision.number == (
        select(func.max(sibling.number))
        .where(sibling.run_id == Revision.run_id)
        .correlate(Revision)
        .scalar_subquery()
    )
    decision = (
        select(func.max(ReviewEvent.id))
        .where(ReviewEvent.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    # The active record and plan are each unique per revision. Keep historical
    # rows only while they still have a plan or an unrevoked publication.
    return (
        select(
            Revision.run_id,
            Revision.number,
            Revision.title,
            Revision.channel,
            Revision.kind,
            DraftRun.brief["topic"].as_string().label("topic"),
            latest.label("current"),
            ReviewEvent.id.label("event_id"),
            ReviewEvent.action,
            Simulation.id.label("record_id"),
            Simulation.account_name,
            Simulation.created_at,
            Simulation.note_url.is_not(None).label("manual"),
            CalendarPlan,
        )
        .select_from(Revision)
        .join(DraftRun, DraftRun.id == Revision.run_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .outerjoin(ReviewEvent, ReviewEvent.id == decision)
        .outerjoin(
            Simulation,
            and_(
                Simulation.revision_id == Revision.id,
                Simulation.undone_at.is_(None),
                Simulation.account_id.in_(
                    select(Account.id).where(Account.product_id == product_id)
                ),
            ),
        )
        .outerjoin(
            CalendarPlan,
            and_(
                CalendarPlan.revision_id == Revision.id,
                CalendarPlan.product_id == product_id,
                CalendarPlan.cancelled_at.is_(None),
            ),
        )
        .where(
            Document.product_id == product_id,
            DraftRun.state == "draft",
            or_(latest, Simulation.id.is_not(None), CalendarPlan.id.is_not(None)),
        )
        .order_by(Revision.run_id.desc())
    )


def _plan(plan: CalendarPlan, manuscript=None) -> Plan:
    return Plan(
        id=plan.id,
        version=plan.version,
        planned_at=plan.planned_at,
        note=plan.note,
        topic=(manuscript.title or manuscript.topic) if manuscript else plan.topic,
        channel=manuscript.channel if manuscript else plan.channel,
        kind=manuscript.kind if manuscript else plan.kind,
        run_id=manuscript.run_id if manuscript else None,
        revision=manuscript.number if manuscript else None,
        record_id=manuscript.record_id if manuscript else None,
    )


def overview(db: Session, product_id: int) -> Overview:
    ideas = select(CalendarPlan).where(
        CalendarPlan.product_id == product_id,
        CalendarPlan.cancelled_at.is_(None),
        CalendarPlan.revision_id.is_(None),
    )
    plans = [_plan(idea) for idea in db.scalars(ideas)]
    drafts = []
    records = []
    for row in db.execute(_manuscripts(product_id)):
        if row.CalendarPlan:
            plans.append(_plan(row.CalendarPlan, row))
        if row.current:
            drafts.append(
                Draft(
                    id=row.run_id,
                    revision=row.number,
                    event_id=row.event_id or 0,
                    title=row.title,
                    topic=row.topic,
                    channel=row.channel,
                    kind=row.kind,
                    status=STATES[row.action] if row.action else "draft",
                    record_id=row.record_id,
                )
            )
        if row.record_id:
            records.append(
                Record(
                    id=row.record_id,
                    run_id=row.run_id,
                    revision=row.number,
                    title=row.title,
                    topic=row.topic,
                    channel=row.channel,
                    kind=row.kind,
                    account_name=row.account_name,
                    created_at=row.created_at,
                    manual=row.manual,
                    current=row.current,
                )
            )
    if plans:
        names = dict(
            db.execute(
                select(PlanLink.plan_id, Campaign.name)
                .join(Campaign)
                .where(Campaign.product_id == product_id)
            ).all()
        )
        for plan in plans:
            plan.campaign_name = names.get(plan.id)
    plans.sort(key=lambda plan: (plan.planned_at, plan.id))
    records.sort(key=lambda record: record.id, reverse=True)
    return Overview(now=timestamp(), plans=plans, drafts=drafts, records=records)
