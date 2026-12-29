"""Workspace-scoped background task history and recovery markers."""

import sqlalchemy as sa
from alembic import op

revision = "0012_jobs"
down_revision = "0011_brand"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("request_key", sa.String, nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("run_id", sa.Integer, sa.ForeignKey("draft_runs.id")),
        sa.Column("revision", sa.Integer),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("total", sa.Integer, nullable=False),
        sa.Column("completed", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("started_at", sa.String),
        sa.Column("finished_at", sa.String),
        sa.Column("events", sa.JSON, nullable=False),
        sa.Column("draft_ids", sa.JSON, nullable=False),
        sa.Column("reserved_ids", sa.JSON, nullable=False),
        sa.Column("sent", sa.Integer, nullable=False),
        sa.Column("skipped", sa.Integer, nullable=False),
        sa.Column("selection", sa.JSON),
        sa.Column("retried_by", sa.Integer),
        sa.UniqueConstraint("product_id", "request_key"),
    )
    op.create_index("ix_jobs_product_id_id", "background_jobs", ["product_id", "id"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM background_jobs LIMIT 1")):
        raise RuntimeError("仍有后台任务记录，回退会丢失执行历史和防重复提交信息。")
    op.drop_table("background_jobs")
