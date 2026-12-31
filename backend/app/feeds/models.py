from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Feed(Base):
    __tablename__ = "feed_subscriptions"
    __table_args__ = (
        UniqueConstraint("product_id", "url", name="uq_feed_url"),
        CheckConstraint("interval_hours IN (0,1,6,12,24)", name="ck_feed_interval"),
        Index("ix_feed_due", "next_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    name: Mapped[str]
    url: Mapped[str]
    category: Mapped[str]
    interval_hours: Mapped[int]
    paused: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    next_at: Mapped[str | None]
    last_checked_at: Mapped[str | None]
    last_success_at: Mapped[str | None]
    last_error: Mapped[str | None]
    added: Mapped[int] = mapped_column(default=0)
    skipped: Mapped[int] = mapped_column(default=0)
    etag: Mapped[str | None]
    modified: Mapped[str | None]


class Article(Base):
    __tablename__ = "feed_articles"
    __table_args__ = (
        UniqueConstraint("product_id", "link", name="uq_article_project_link"),
        UniqueConstraint("feed_id", "identity", name="uq_article_origin"),
        CheckConstraint("state IN ('pending','dismissed','saved')", name="ck_article_state"),
        Index("ix_article_inbox", "product_id", "state", "id"),
        Index("ix_feed_day", "product_id", "collected_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    feed_id: Mapped[int] = mapped_column(ForeignKey("feed_subscriptions.id", ondelete="CASCADE"))
    identity: Mapped[str]
    title: Mapped[str]
    summary: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None]
    published_on: Mapped[str | None]
    collected_at: Mapped[str]
    category: Mapped[str]
    state: Mapped[str] = mapped_column(default="pending")
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("market_signals.id"))
