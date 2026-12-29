"""Add independent revisions and decisions. Import only completed drafts."""

import sqlalchemy as sa
from alembic import op

revision = "0003_review"
down_revision = "0002_drafts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("draft_runs", sa.Column("topic_id", sa.Integer, nullable=True))
    op.create_table(
        "revisions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("run_id", sa.Integer, sa.ForeignKey("draft_runs.id"), nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("channel", sa.String, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("audience", sa.String, nullable=False),
        sa.Column("version_id", sa.Integer, sa.ForeignKey("versions.id"), nullable=False),
        sa.Column("excerpts", sa.JSON, nullable=False),
        sa.UniqueConstraint("run_id", "number"),
    )
    op.create_table(
        "review_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "revision_id", sa.Integer, sa.ForeignKey("revisions.id"), index=True, nullable=False
        ),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("reason", sa.String, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
    )
    op.execute("""
        INSERT INTO revisions
            (run_id, number, created_at, title, body, channel, kind, audience, version_id, excerpts)
        SELECT id, 1, created_at, '', body, json_extract(brief, '$.channel'),
            json_extract(brief, '$.kind'), json_extract(brief, '$.audience'),
            version_id, json_extract(brief, '$.excerpts')
        FROM draft_runs WHERE state='draft' AND body IS NOT NULL
    """)


def downgrade() -> None:
    op.drop_table("review_events")
    op.drop_table("revisions")
    op.drop_column("draft_runs", "topic_id")
