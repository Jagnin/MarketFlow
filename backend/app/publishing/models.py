from sqlalchemy import JSON, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Simulation(Base):
    """Shared offline ledger. A note URL marks a user-reported post, not platform verification."""

    __tablename__ = "publication_simulations"
    __table_args__ = (
        Index(
            "uq_active_simulation",
            "revision_id",
            unique=True,
            sqlite_where=text("undone_at IS NULL"),
            postgresql_where=text("undone_at IS NULL"),
        ),
        Index(
            "uq_publication_note_url",
            "note_url",
            unique=True,
            sqlite_where=text("note_url IS NOT NULL"),
            postgresql_where=text("note_url IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revisions.id"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("review_events.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    account_name: Mapped[str]
    created_at: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    metrics: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    undone_at: Mapped[str | None]
    note_url: Mapped[str | None]
