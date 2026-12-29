"""Keep editable image plans and paid planning calls separate from manuscripts."""

import sqlalchemy as sa
from alembic import op

revision = "0010_planning"
down_revision = "0009_gallery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_plans",
        sa.Column("revision_id", sa.Integer, sa.ForeignKey("revisions.id"), primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("style", sa.String, nullable=False),
        sa.Column("shape", sa.String, nullable=False),
        sa.Column("pages", sa.JSON, nullable=False),
    )
    op.create_table(
        "plan_charges",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("revision_id", sa.Integer, sa.ForeignKey("revisions.id"), nullable=False),
        sa.Column("created_at", sa.String, nullable=False, index=True),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.Column("cost_micro", sa.Integer, nullable=False),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM saved_plans UNION ALL SELECT 1 FROM plan_charges LIMIT 1")
    ):
        raise RuntimeError("回退会丢失图文策划草案或用量记录。")
    op.drop_table("plan_charges")
    op.drop_table("saved_plans")
