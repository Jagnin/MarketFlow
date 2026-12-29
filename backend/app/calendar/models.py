from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CalendarPlan(Base):
    """Link immutable manuscript revisions or hold a standalone idea, never both."""

    __tablename__ = "calendar_plans"
    __table_args__ = (
        CheckConstraint(
            "(revision_id IS NOT NULL AND topic IS NULL AND channel IS NULL AND kind IS NULL)"
            " OR (revision_id IS NULL AND topic IS NOT NULL AND channel IS NOT NULL AND kind IS NOT NULL)",
            name="ck_calendar_target",
        ),
        Index("ix_calendar_product_time", "product_id", "planned_at", "id"),
        Index(
            "uq_calendar_revision",
            "revision_id",
            unique=True,
            sqlite_where=text("cancelled_at IS NULL AND revision_id IS NOT NULL"),
            postgresql_where=text("cancelled_at IS NULL AND revision_id IS NOT NULL"),
        ),
        Index(
            "uq_calendar_idea",
            "product_id",
            "planned_at",
            "channel",
            "kind",
            "topic",
            unique=True,
            sqlite_where=text("cancelled_at IS NULL AND revision_id IS NULL"),
            postgresql_where=text("cancelled_at IS NULL AND revision_id IS NULL"),
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    version: Mapped[int] = mapped_column(default=1)
    planned_at: Mapped[str]
    note: Mapped[str] = mapped_column(Text)
    revision_id: Mapped[int | None] = mapped_column(ForeignKey("revisions.id"))
    topic: Mapped[str | None]
    channel: Mapped[str | None]
    kind: Mapped[str | None]
    cancelled_at: Mapped[str | None]
