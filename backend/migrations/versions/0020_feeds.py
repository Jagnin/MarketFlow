"""Public feed subscriptions and an inbox separate from editorial evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0020_feeds"
down_revision = "0019_intelligence"
branch_labels = None
depends_on = None


def _project():
    return sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False)


def upgrade():
    op.create_table(
        "feed_subscriptions",
        sa.Column("id", sa.Integer, primary_key=True),
        _project(),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("url", sa.String, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("interval_hours", sa.Integer, nullable=False),
        sa.Column("paused", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("next_at", sa.String),
        sa.Column("last_checked_at", sa.String),
        sa.Column("last_success_at", sa.String),
        sa.Column("last_error", sa.String),
        sa.Column("added", sa.Integer, nullable=False),
        sa.Column("skipped", sa.Integer, nullable=False),
        sa.Column("etag", sa.String),
        sa.Column("modified", sa.String),
        sa.UniqueConstraint("product_id", "url", name="uq_feed_url"),
        sa.CheckConstraint("interval_hours IN (0,1,6,12,24)", name="ck_feed_interval"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_feed_due", "feed_subscriptions", ["next_at"])
    op.create_table(
        "feed_articles",
        sa.Column("id", sa.Integer, primary_key=True),
        _project(),
        sa.Column(
            "feed_id",
            sa.Integer,
            sa.ForeignKey("feed_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("identity", sa.String, nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("link", sa.String),
        sa.Column("published_on", sa.String),
        sa.Column("collected_at", sa.String, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("signal_id", sa.Integer, sa.ForeignKey("market_signals.id")),
        sa.UniqueConstraint("product_id", "link", name="uq_article_project_link"),
        sa.UniqueConstraint("feed_id", "identity", name="uq_article_origin"),
        sa.CheckConstraint("state IN ('pending','dismissed','saved')", name="ck_article_state"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_article_inbox", "feed_articles", ["product_id", "state", "id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM feed_subscriptions LIMIT 1")):
        raise RuntimeError("已有订阅或采集记录，请先备份并核对，再决定是否回退。")
    op.drop_table("feed_articles")
    op.drop_table("feed_subscriptions")
