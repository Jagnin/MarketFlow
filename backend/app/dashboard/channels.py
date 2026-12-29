"""Keep account day totals separate from per-post lifetime measurements."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.accounts.models import Account, DailyEntry
from app.accounts.schemas import Entry, Platform
from app.library.models import Document, Version
from app.publishing.models import Simulation
from app.review.models import Revision


class AccountStats(BaseModel):
    id: int
    name: str
    channel: Platform
    entries: list[Entry]


class PublicationStats(BaseModel):
    channel: Platform
    kind: Literal["manual", "simulation"]
    posts: int
    measured: int
    view_posts: int
    views: str | None
    likes: str | None
    comments: str | None
    saves: str | None


class Channels(BaseModel):
    accounts: list[AccountStats]
    publications: list[PublicationStats]


def _accounts(db: Session, product_id: int, start: date, end: date) -> list[AccountStats]:
    # The date filter belongs to the join: an active account with no data is still visible.
    query = (
        select(Account.id, Account.name, Account.channel, DailyEntry)
        .outerjoin(
            DailyEntry,
            and_(
                DailyEntry.account_id == Account.id,
                DailyEntry.day.between(start.isoformat(), end.isoformat()),
            ),
        )
        .where(Account.product_id == product_id, Account.archived.is_(False))
        .order_by(Account.id, DailyEntry.day)
    )
    rows: dict[int, AccountStats] = {}
    for account_id, name, channel, entry in db.execute(query):
        if account_id not in rows:
            rows[account_id] = AccountStats(id=account_id, name=name, channel=channel, entries=[])
        if entry is not None:
            rows[account_id].entries.append(Entry.model_validate(entry))
    return list(rows.values())


@dataclass
class _Totals:
    posts: int = 0
    measured: int = 0
    view_posts: int = 0
    values: dict[str, int] = field(default_factory=dict)

    def add(self, metrics: dict | None) -> None:
        self.posts += 1
        supplied = {key: n for key, n in (metrics or {}).items() if n is not None}
        if supplied:
            self.measured += 1
            self.view_posts += int("views" in supplied)
            for key, n in supplied.items():
                self.values[key] = self.values.get(key, 0) + n

    def total(self, key: str) -> str | None:
        # Keep large totals exact in JavaScript. A reported zero differs from an absent value.
        return str(self.values[key]) if key in self.values else None


def _publications(db: Session, product_id: int, start: date, end: date) -> list[PublicationStats]:
    # Publication timestamps are recorded in Beijing time. Retain old revisions and
    # archived destinations, and check both sides of the product boundary.
    query = (
        select(Account.channel, Simulation.note_url.is_not(None), Simulation.metrics)
        .select_from(Simulation)
        .join(Account, Account.id == Simulation.account_id)
        .join(Revision, Revision.id == Simulation.revision_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .where(
            Account.product_id == product_id,
            Document.product_id == product_id,
            Simulation.undone_at.is_(None),
            Simulation.created_at >= start.isoformat(),
            Simulation.created_at < (end + timedelta(days=1)).isoformat(),
        )
        .execution_options(yield_per=500)
    )
    groups: dict[tuple[Platform, bool], _Totals] = {}
    for channel, manual, metrics in db.execute(query):
        key = (channel, manual)
        if key not in groups:
            groups[key] = _Totals()
        groups[key].add(metrics)
    return [
        PublicationStats(
            channel=channel,
            kind="manual" if manual else "simulation",
            posts=group.posts,
            measured=group.measured,
            view_posts=group.view_posts,
            views=group.total("views"),
            likes=group.total("likes"),
            comments=group.total("comments"),
            saves=group.total("saves"),
        )
        for (channel, manual), group in sorted(groups.items())
    ]


def channels(db: Session, product_id: int, start: date, end: date) -> Channels:
    return Channels(
        accounts=_accounts(db, product_id, start, end),
        publications=_publications(db, product_id, start, end),
    )
