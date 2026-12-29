"""Preserve writing inputs, results and budget reservations."""

import sqlalchemy as sa
from alembic import op

revision = "0002_drafts"
down_revision = "0001_library"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "draft_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("version_id", sa.Integer, sa.ForeignKey("versions.id"), nullable=False),
        sa.Column("created_at", sa.String, nullable=False, index=True),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("brief", sa.JSON, nullable=False),
        sa.Column("body", sa.Text),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.Column("cost_micro", sa.Integer, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("draft_runs")
