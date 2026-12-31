from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        UniqueConstraint("product_id", "name_key", name="uq_campaign_name"),
        CheckConstraint(
            "state IN ('draft','active','paused','completed')", name="ck_campaign_state"
        ),
        CheckConstraint("start_on <= end_on", name="ck_campaign_dates"),
        CheckConstraint(
            "budget_fen >= 0 AND target_posts > 0 AND (target_views IS NULL OR target_views > 0)",
            name="ck_campaign_targets",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    name: Mapped[str]
    name_key: Mapped[str]
    goal: Mapped[str]
    audience: Mapped[str]
    start_on: Mapped[str]
    end_on: Mapped[str]
    channels: Mapped[list[str]] = mapped_column(JSON)
    budget_fen: Mapped[int]
    target_posts: Mapped[int]
    target_views: Mapped[int | None]
    state: Mapped[str] = mapped_column(default="draft")
    archived: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str]
    updated_at: Mapped[str]


class CampaignSignal(Base):
    __tablename__ = "campaign_signals"

    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("market_signals.id"), primary_key=True)
    position: Mapped[int]


class PlanLink(Base):
    __tablename__ = "campaign_plans"

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("calendar_plans.id"), primary_key=True, autoincrement=False
    )
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)


class RecordLink(Base):
    __tablename__ = "campaign_records"

    record_id: Mapped[int] = mapped_column(
        ForeignKey("publication_simulations.id"), primary_key=True, autoincrement=False
    )
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)


class Expense(Base):
    __tablename__ = "campaign_expenses"
    __table_args__ = (
        Index("ix_campaign_expense", "campaign_id", "spent_on", "id"),
        CheckConstraint("amount_fen > 0", name="ck_campaign_spending"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"))
    spent_on: Mapped[str]
    amount_fen: Mapped[int]
    note: Mapped[str]
    voided: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[str]
    voided_at: Mapped[str | None]
