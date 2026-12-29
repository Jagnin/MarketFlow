"""Version-bound local publication simulations and manually reported post metrics."""

import sqlalchemy as sa
from alembic import op

revision = "0007_publishing"
down_revision = "0006_cover_text"
branch_labels = None
depends_on = None

TABLE = "publication_simulations"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "revision_id", sa.Integer, sa.ForeignKey("revisions.id"), nullable=False, index=True
        ),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("review_events.id"), nullable=False),
        sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("account_name", sa.String, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("metrics", sa.JSON(none_as_null=True)),
        sa.Column("undone_at", sa.String),
    )
    active = sa.text("undone_at IS NULL")
    op.create_index(
        "uq_active_simulation",
        TABLE,
        ["revision_id"],
        unique=True,
        sqlite_where=active,
        postgresql_where=active,
    )


def downgrade() -> None:
    op.drop_table(TABLE)
