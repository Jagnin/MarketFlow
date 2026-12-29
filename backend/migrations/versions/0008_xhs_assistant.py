"""Identify manually registered notes while preserving existing simulated records."""

import sqlalchemy as sa
from alembic import op

revision = "0008_xhs_assistant"
down_revision = "0007_publishing"
branch_labels = None
depends_on = None

TABLE = "publication_simulations"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("note_url", sa.String, nullable=True))
    registered = sa.text("note_url IS NOT NULL")
    op.create_index(
        "uq_publication_note_url",
        TABLE,
        ["note_url"],
        unique=True,
        sqlite_where=registered,
        postgresql_where=registered,
    )


def downgrade() -> None:
    # Older versions would falsely label these entries as simulated.
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM publication_simulations WHERE note_url IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("仍有手工登记的笔记，回退会丢失链接并误标为模拟记录。")
    op.drop_index("uq_publication_note_url", table_name=TABLE)
    op.drop_column(TABLE, "note_url")
