"""Group existing plans and publications under project campaigns."""

import sqlalchemy as sa
from alembic import op

revision = "0022_campaigns"
down_revision = "0021_briefings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("name_key", sa.String, nullable=False),
        sa.Column("goal", sa.String, nullable=False),
        sa.Column("audience", sa.String, nullable=False),
        sa.Column("start_on", sa.String, nullable=False),
        sa.Column("end_on", sa.String, nullable=False),
        sa.Column("channels", sa.JSON, nullable=False),
        sa.Column("budget_fen", sa.Integer, nullable=False),
        sa.Column("target_posts", sa.Integer, nullable=False),
        sa.Column("target_views", sa.Integer),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("archived", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("updated_at", sa.String, nullable=False),
        sa.UniqueConstraint("product_id", "name_key", name="uq_campaign_name"),
        sa.CheckConstraint(
            "state IN ('draft','active','paused','completed')", name="ck_campaign_state"
        ),
        sa.CheckConstraint("start_on <= end_on", name="ck_campaign_dates"),
        sa.CheckConstraint(
            "budget_fen >= 0 AND target_posts > 0 AND (target_views IS NULL OR target_views > 0)",
            name="ck_campaign_targets",
        ),
    )
    op.create_table(
        "campaign_signals",
        sa.Column("campaign_id", sa.Integer, sa.ForeignKey("campaigns.id"), primary_key=True),
        sa.Column("signal_id", sa.Integer, sa.ForeignKey("market_signals.id"), primary_key=True),
        sa.Column("position", sa.Integer, nullable=False),
    )
    for table, column, target in (
        ("campaign_plans", "plan_id", "calendar_plans.id"),
        ("campaign_records", "record_id", "publication_simulations.id"),
    ):
        op.create_table(
            table,
            sa.Column(
                column, sa.Integer, sa.ForeignKey(target), primary_key=True, autoincrement=False
            ),
            sa.Column("campaign_id", sa.Integer, sa.ForeignKey("campaigns.id"), nullable=False),
        )
        op.create_index(f"ix_{table}_campaign_id", table, ["campaign_id"])
    op.create_table(
        "campaign_expenses",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("campaign_id", sa.Integer, sa.ForeignKey("campaigns.id"), nullable=False),
        sa.Column("spent_on", sa.String, nullable=False),
        sa.Column("amount_fen", sa.Integer, nullable=False),
        sa.Column("note", sa.String, nullable=False),
        sa.Column("voided", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("voided_at", sa.String),
        sa.CheckConstraint("amount_fen > 0", name="ck_campaign_spending"),
    )
    op.create_index("ix_campaign_expense", "campaign_expenses", ["campaign_id", "spent_on", "id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM campaigns LIMIT 1")):
        raise RuntimeError("仍有营销活动，已停止回退。")
    for table in (
        "campaign_expenses",
        "campaign_records",
        "campaign_plans",
        "campaign_signals",
        "campaigns",
    ):
        op.drop_table(table)
