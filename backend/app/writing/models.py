from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DraftRun(Base):
    """One local draft or paid attempt. The source version owns the product relation."""

    __tablename__ = "draft_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The first run ID groups related platform drafts. Legacy singles use their own ID.
    topic_id: Mapped[int | None]
    version_id: Mapped[int] = mapped_column(ForeignKey("versions.id"))
    created_at: Mapped[str] = mapped_column(index=True)
    model: Mapped[str]
    state: Mapped[str]
    brief: Mapped[dict] = mapped_column(JSON)
    # Local templates and older runs predate version tracking. Zero means built-in.
    prompt_versions: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    body: Mapped[str | None] = mapped_column(Text, deferred=True)
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    # Integer millionths of a yuan. Keep the reservation if usage is unknown.
    cost_micro: Mapped[int]
