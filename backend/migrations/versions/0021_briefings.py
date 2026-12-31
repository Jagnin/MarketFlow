"""Save daily marketing briefs and keep their approved leads and topic links."""

import sqlalchemy as sa
from alembic import op

revision = "0021_briefings"
down_revision = "0020_feeds"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "intelligence_charges",
        sa.Column("kind", sa.String, nullable=False, server_default="intelligence"),
    )
    op.create_index("ix_feed_day", "feed_articles", ["product_id", "collected_at"])
    op.create_table(
        "daily_briefings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("day", sa.String, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
        sa.Column("origin", sa.String, nullable=False),
        sa.Column("automatic", sa.Boolean, nullable=False),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("focus", sa.JSON, nullable=False),
        sa.Column("content", sa.JSON, nullable=False),
        sa.UniqueConstraint("product_id", "day", "fingerprint", "origin", name="uq_briefing_input"),
    )
    op.create_table(
        "briefing_sources",
        sa.Column("report_id", sa.Integer, sa.ForeignKey("daily_briefings.id"), primary_key=True),
        sa.Column("signal_id", sa.Integer, sa.ForeignKey("market_signals.id"), primary_key=True),
        sa.Column("position", sa.Integer, nullable=False),
    )
    op.create_table(
        "briefing_adoptions",
        sa.Column("report_id", sa.Integer, sa.ForeignKey("daily_briefings.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("editorial_ideas.id"), nullable=False),
    )


def downgrade():
    conn = op.get_bind()
    if conn.scalar(sa.text("SELECT 1 FROM daily_briefings LIMIT 1")) or conn.scalar(
        sa.text("SELECT 1 FROM intelligence_charges WHERE kind='briefing' LIMIT 1")
    ):
        raise RuntimeError("仍有每日简报或相关用量记录，已停止回退。")
    op.drop_table("briefing_adoptions")
    op.drop_table("briefing_sources")
    op.drop_table("daily_briefings")
    op.drop_index("ix_feed_day", table_name="feed_articles")
    op.drop_column("intelligence_charges", "kind")
