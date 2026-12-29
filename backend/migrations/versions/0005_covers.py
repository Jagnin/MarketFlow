"""Keep image bytes on a separate immutable asset shared across text edits."""

import sqlalchemy as sa
from alembic import op

revision = "0005_covers"
down_revision = "0004_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cover_assets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("mime", sa.String, nullable=False),
        sa.Column("origin", sa.String, nullable=False),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("data", sa.LargeBinary, nullable=False),
    )
    # SQLite can add a nullable inline reference without rebuilding revisions,
    # which is already referenced by review_events.
    op.execute("ALTER TABLE revisions ADD COLUMN cover_id INTEGER REFERENCES cover_assets(id)")


def downgrade() -> None:
    op.drop_column("revisions", "cover_id")
    op.drop_table("cover_assets")
