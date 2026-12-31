"""Stored versions refer to immutable observations and to explicitly adopted topics."""

from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Snapshot(Base):
    __tablename__ = "daily_briefings"
    __table_args__ = (
        UniqueConstraint("product_id", "day", "fingerprint", "origin", name="uq_briefing_input"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    day: Mapped[str]
    created_at: Mapped[str]
    fingerprint: Mapped[str]
    origin: Mapped[str]
    automatic: Mapped[bool]
    model: Mapped[str]
    focus: Mapped[dict] = mapped_column(JSON)
    content: Mapped[dict] = mapped_column(JSON)


class Reference(Base):
    __tablename__ = "briefing_sources"

    report_id: Mapped[int] = mapped_column(ForeignKey("daily_briefings.id"), primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("market_signals.id"), primary_key=True)
    position: Mapped[int]


class Adoption(Base):
    __tablename__ = "briefing_adoptions"

    report_id: Mapped[int] = mapped_column(ForeignKey("daily_briefings.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("editorial_ideas.id"))
