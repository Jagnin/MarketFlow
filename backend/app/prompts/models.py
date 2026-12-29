from sqlalchemy import ForeignKey, ForeignKeyConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class PromptSlot(Base):
    """Use an empty channel for the non-platform slots so the whole key is non-null."""

    __tablename__ = "prompt_slots"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    scope: Mapped[str] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(primary_key=True)
    revision: Mapped[int]
    active: Mapped[int]


class PromptVersion(Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "scope", "channel"],
            ["prompt_slots.product_id", "prompt_slots.scope", "prompt_slots.channel"],
        ),
    )

    product_id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str]
