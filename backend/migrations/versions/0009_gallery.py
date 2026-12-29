"""Keep existing covers at position one and preserve per-revision gallery order."""

import sqlalchemy as sa
from alembic import op

revision = "0009_gallery"
down_revision = "0008_xhs_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "revision_images",
        sa.Column("revision_id", sa.Integer, sa.ForeignKey("revisions.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("asset_id", sa.Integer, sa.ForeignKey("cover_assets.id"), nullable=False),
        sa.UniqueConstraint("revision_id", "asset_id"),
        sa.CheckConstraint("position BETWEEN 2 AND 9"),
    )
    op.add_column("review_events", sa.Column("checked_images", sa.JSON, nullable=True))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM revision_images LIMIT 1")):
        raise RuntimeError("仍有多图稿件或历史版本，回退会丢失配图顺序和逐图审核记录。")
    op.drop_column("review_events", "checked_images")
    op.drop_table("revision_images")
