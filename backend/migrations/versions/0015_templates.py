"""Reusable brand presets are independent of the active product defaults."""

import sqlalchemy as sa
from alembic import op

revision = "0015_templates"
down_revision = "0014_assets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "brand_templates",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("title_key", sa.String, nullable=False),
        sa.Column("brand", sa.JSON, nullable=False),
        sa.UniqueConstraint("product_id", "title_key"),
        sqlite_autoincrement=True,
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM brand_templates LIMIT 1")):
        raise RuntimeError("品牌模板仍有记录，回退会丢失已保存的模板。")
    op.drop_table("brand_templates")
