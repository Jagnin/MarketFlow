from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("product_id", "channel", "name_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    channel: Mapped[str]
    name: Mapped[str]
    name_key: Mapped[str]
    archived: Mapped[bool] = mapped_column(default=False)


class DailyEntry(Base):
    """Followers are a snapshot. The remaining counts cover this Beijing calendar day."""

    __tablename__ = "account_entries"

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    day: Mapped[str] = mapped_column(primary_key=True)
    followers: Mapped[int]
    views: Mapped[int]
    likes: Mapped[int]
    comments: Mapped[int]
    shares: Mapped[int]
