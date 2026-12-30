"""Project intelligence, referenced topic proposals and model charges."""

import sqlalchemy as sa
from alembic import op

revision = "0019_intelligence"
down_revision = "0018_projects"
branch_labels = None
depends_on = None


def _project():
    return sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False)


def upgrade():
    op.create_table(
        "market_signals",
        sa.Column("id", sa.Integer, primary_key=True),
        _project(),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("observed_on", sa.String, nullable=False),
        sa.Column("archived", sa.Boolean, nullable=False),
    )
    op.create_index("ix_signal_project", "market_signals", ["product_id", "observed_on", "id"])
    op.create_table(
        "editorial_ideas",
        sa.Column("id", sa.Integer, primary_key=True),
        _project(),
        *(
            sa.Column(name, sa.String, nullable=False)
            for name in (
                "created_at",
                "model",
                "topic",
                "audience",
                "channel",
                "kind",
                "angle",
                "reason",
                "state",
            )
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("plan_id", sa.Integer, sa.ForeignKey("calendar_plans.id"), unique=True),
        sa.CheckConstraint("state IN ('candidate','saved','dismissed')", name="ck_idea_state"),
    )
    op.create_index("ix_idea_project", "editorial_ideas", ["product_id", "id"])
    op.create_table(
        "idea_evidence",
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("editorial_ideas.id"), primary_key=True),
        sa.Column("signal_id", sa.Integer, sa.ForeignKey("market_signals.id"), primary_key=True),
        sa.Column("position", sa.Integer, nullable=False),
    )
    op.create_table(
        "intelligence_charges",
        sa.Column("id", sa.Integer, primary_key=True),
        _project(),
        sa.Column("created_at", sa.String, nullable=False, index=True),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.Column("cost_micro", sa.Integer, nullable=False),
    )


def downgrade():
    tables = ("intelligence_charges", "idea_evidence", "editorial_ideas", "market_signals")
    for table in tables:
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("仍有市场情报、选题或用量记录，已停止回退。")
    for table in tables:
        op.drop_table(table)
