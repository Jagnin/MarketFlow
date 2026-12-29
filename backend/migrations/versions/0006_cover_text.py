"""Preserve the base image for reversible local lettering."""

from alembic import op

revision = "0006_cover_text"
down_revision = "0005_covers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE cover_assets ADD COLUMN source_id INTEGER REFERENCES cover_assets(id)")
    op.execute("ALTER TABLE cover_assets ADD COLUMN layout JSON")


def downgrade() -> None:
    op.drop_column("cover_assets", "layout")
    op.drop_column("cover_assets", "source_id")
