"""Assemble a project desk in the caller's SQLite snapshot."""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calendar import read as calendar
from app.intelligence import service as intelligence
from app.providers.catalog import TEMPLATE

from .models import Campaign, CampaignSignal, Expense, RecordLink
from .progress import progress
from .schemas import Brief, CampaignInfo, Desk, ExpenseInfo


def desk(db: Session, product_id: int) -> Desk:
    intel = intelligence.overview(db, product_id, TEMPLATE)
    agenda = calendar.overview(db, product_id)
    now = agenda.now[:16]
    scope = Campaign.product_id == product_id
    rows = list(db.scalars(select(Campaign).where(scope).order_by(Campaign.id.desc())))
    progress_by_id = progress(db, product_id, rows, now)
    references = defaultdict(list)
    for link in db.scalars(
        select(CampaignSignal).join(Campaign).where(scope).order_by(CampaignSignal.position)
    ):
        references[link.campaign_id].append(link.signal_id)
    cited = {sid for ids in references.values() for sid in ids}
    expenses = defaultdict(list)
    for expense in db.scalars(
        select(Expense)
        .join(Campaign)
        .where(scope)
        .order_by(Expense.spent_on.desc(), Expense.id.desc())
    ):
        expenses[expense.campaign_id].append(
            ExpenseInfo.model_validate(expense, from_attributes=True)
        )
    campaigns = []
    for row in rows:
        fields = {key: getattr(row, key) for key in Brief.model_fields if key != "signal_ids"}
        ledger = expenses[row.id]
        campaigns.append(
            CampaignInfo(
                **fields,
                id=row.id,
                version=row.version,
                state=row.state,
                archived=row.archived,
                signal_ids=references[row.id],
                expenses=ledger,
                spent_fen=sum(item.amount_fen for item in ledger if not item.voided),
                progress=progress_by_id[row.id],
            )
        )
    linked = set(db.scalars(select(RecordLink.record_id).join(Campaign).where(scope)))
    planned = {(p.run_id, p.revision) for p in agenda.plans}
    linked.update(p.record_id for p in agenda.plans if p.record_id is not None)
    return Desk(
        now=now,
        campaigns=campaigns,
        signals=[s for s in intel.signals if not s.archived or s.id in cited],
        ideas=[i for i in intel.ideas if i.plan_id is None and i.state != "dismissed"],
        plans=[p for p in agenda.plans if p.campaign_name is None],
        drafts=[d for d in agenda.drafts if not d.record_id and (d.id, d.revision) not in planned],
        records=[r for r in agenda.records if r.id not in linked],
    )
