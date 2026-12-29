from sqlalchemy import JSON, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Job(Base):
    __tablename__ = "background_jobs"
    __table_args__ = (
        UniqueConstraint("product_id", "request_key"),
        Index("ix_jobs_product_id_id", "product_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    request_key: Mapped[str]
    fingerprint: Mapped[str]
    kind: Mapped[str]
    run_id: Mapped[int | None] = mapped_column(ForeignKey("draft_runs.id"))
    revision: Mapped[int | None]
    status: Mapped[str]
    message: Mapped[str]
    total: Mapped[int]
    completed: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str]
    started_at: Mapped[str | None]
    finished_at: Mapped[str | None]
    events: Mapped[list] = mapped_column(JSON, deferred=True)
    draft_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Mark calls before sending so crash recovery never refunds an uncertain charge.
    reserved_ids: Mapped[list] = mapped_column(JSON, default=list, deferred=True)
    sent: Mapped[int] = mapped_column(default=0)
    skipped: Mapped[int] = mapped_column(default=0)
    # Only local template selections can be retried. No excerpts, keys or tickets.
    selection: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), deferred=True)
    retried_by: Mapped[int | None]
