"""Local, version-bound plans independent of the existing publication ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0017_calendar"
down_revision = "0016_prompts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_plans",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("planned_at", sa.String, nullable=False),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("revision_id", sa.Integer, sa.ForeignKey("revisions.id")),
        sa.Column("topic", sa.String),
        sa.Column("channel", sa.String),
        sa.Column("kind", sa.String),
        sa.Column("cancelled_at", sa.String),
        sa.CheckConstraint(
            "(revision_id IS NOT NULL AND topic IS NULL AND channel IS NULL AND kind IS NULL)"
            " OR (revision_id IS NULL AND topic IS NOT NULL AND channel IS NOT NULL AND kind IS NOT NULL)",
            name="ck_calendar_target",
        ),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "ix_calendar_product_time", "calendar_plans", ["product_id", "planned_at", "id"]
    )
    op.create_index(
        "uq_calendar_revision",
        "calendar_plans",
        ["revision_id"],
        unique=True,
        sqlite_where=sa.text("cancelled_at IS NULL AND revision_id IS NOT NULL"),
        postgresql_where=sa.text("cancelled_at IS NULL AND revision_id IS NOT NULL"),
    )
    op.create_index(
        "uq_calendar_idea",
        "calendar_plans",
        ["product_id", "planned_at", "channel", "kind", "topic"],
        unique=True,
        sqlite_where=sa.text("cancelled_at IS NULL AND revision_id IS NULL"),
        postgresql_where=sa.text("cancelled_at IS NULL AND revision_id IS NULL"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM calendar_plans LIMIT 1")):
        raise RuntimeError("内容日历仍有排期记录，回退会丢失计划及取消历史。")
    op.drop_table("calendar_plans")
