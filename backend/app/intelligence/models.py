from sqlalchemy import CheckConstraint, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Signal(Base):
    """Append only. Archiving keeps past references readable."""

    __tablename__ = "market_signals"
    __table_args__ = (Index("ix_signal_project", "product_id", "observed_on", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    title: Mapped[str]
    summary: Mapped[str] = mapped_column(Text)
    source: Mapped[str]
    category: Mapped[str]
    observed_on: Mapped[str]
    archived: Mapped[bool] = mapped_column(default=False)


class Idea(Base):
    __tablename__ = "editorial_ideas"
    __table_args__ = (
        Index("ix_idea_project", "product_id", "id"),
        CheckConstraint("state IN ('candidate','saved','dismissed')", name="ck_idea_state"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    created_at: Mapped[str]
    model: Mapped[str]
    topic: Mapped[str]
    audience: Mapped[str]
    channel: Mapped[str]
    kind: Mapped[str]
    angle: Mapped[str]
    reason: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    state: Mapped[str] = mapped_column(default="candidate")
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("calendar_plans.id"), unique=True)


class Evidence(Base):
    __tablename__ = "idea_evidence"

    idea_id: Mapped[int] = mapped_column(ForeignKey("editorial_ideas.id"), primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("market_signals.id"), primary_key=True)
    position: Mapped[int]


class IntelCharge(Base):
    """One reservation per confirmed request, including failed attempts."""

    __tablename__ = "intelligence_charges"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(server_default="intelligence")
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    created_at: Mapped[str] = mapped_column(index=True)
    model: Mapped[str]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cost_micro: Mapped[int]
