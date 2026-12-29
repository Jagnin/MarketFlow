from sqlalchemy import JSON, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class WorkspaceSettings(Base):
    """A single row shared by all products, with no secrets or filesystem paths."""

    __tablename__ = "workspace_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_workspace_settings_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[int]
    billing_revision: Mapped[int]
    preferences: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
