from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ProjectProfile(Base):
    """A single, validated preference snapshot. The project name stays in products."""

    __tablename__ = "project_profiles"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    revision: Mapped[int]
    preferences: Mapped[dict] = mapped_column(JSON)
