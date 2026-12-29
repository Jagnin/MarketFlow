"""Optional non-secret preferences, shared across products within this database."""

import sqlalchemy as sa
from alembic import op

revision = "0013_settings"
down_revision = "0012_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("billing_revision", sa.Integer, nullable=False),
        sa.Column("preferences", sa.JSON),
        sa.CheckConstraint("id = 1", name="ck_workspace_settings_singleton"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM workspace_settings WHERE preferences IS NOT NULL")
    ):
        raise RuntimeError("工作区仍有自定义系统设置，请先恢复本机默认值。")
    op.drop_table("workspace_settings")
