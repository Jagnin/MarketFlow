"""Attach optional preferences without rewriting products or their existing records."""

import sqlalchemy as sa
from alembic import op

revision = "0018_projects"
down_revision = "0017_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_profiles",
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("preferences", sa.JSON, nullable=False),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM project_profiles LIMIT 1")):
        raise RuntimeError("仍有项目配置，回退会丢失已保存的运营偏好和版本。")
    op.drop_table("project_profiles")
