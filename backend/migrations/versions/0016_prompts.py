"""Version prompt instructions per product and keep optional provenance on draft runs."""

import sqlalchemy as sa
from alembic import op

revision = "0016_prompts"
down_revision = "0015_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prompt_slots",
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), primary_key=True),
        sa.Column("scope", sa.String, primary_key=True),
        sa.Column("channel", sa.String, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("active", sa.Integer, nullable=False),
    )
    op.create_table(
        "prompt_versions",
        sa.Column("product_id", sa.Integer, primary_key=True),
        sa.Column("scope", sa.String, primary_key=True),
        sa.Column("channel", sa.String, primary_key=True),
        sa.Column("number", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id", "scope", "channel"],
            ["prompt_slots.product_id", "prompt_slots.scope", "prompt_slots.channel"],
        ),
    )
    op.add_column("draft_runs", sa.Column("prompt_versions", sa.JSON, nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT 1 FROM prompt_slots LIMIT 1")) or connection.scalar(
        sa.text("SELECT 1 FROM draft_runs WHERE prompt_versions IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("仍有提示词版本或稿件记录，回退会丢失提示词历史。")
    op.drop_column("draft_runs", "prompt_versions")
    op.drop_table("prompt_versions")
    op.drop_table("prompt_slots")
