"""Keep product defaults separate from each saved plan's visual choices."""

import sqlalchemy as sa
from alembic import op

revision = "0011_brand"
down_revision = "0010_planning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_brands",
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("font", sa.String, nullable=False),
        sa.Column("palette", sa.String, nullable=False),
    )
    op.add_column("saved_plans", sa.Column("brand", sa.JSON, nullable=True))


def downgrade() -> None:
    # Older readers reject unknown fields in page and caption JSON.
    if op.get_bind().scalar(
        sa.text("""
            SELECT 1 FROM product_brands
            UNION ALL SELECT 1 FROM saved_plans WHERE brand IS NOT NULL
            UNION ALL SELECT 1 FROM saved_plans, json_each(saved_plans.pages) AS page
                WHERE json_type(page.value, '$.variant') IS NOT NULL
                   OR json_type(page.value, '$.points') IS NOT NULL
            UNION ALL SELECT 1 FROM cover_assets, json_each(cover_assets.layout) AS caption
                WHERE json_type(caption.value, '$.design') IS NOT NULL
            LIMIT 1
        """)
    ):
        raise RuntimeError("回退会丢失品牌设置或导致已有图文策划和历史配图无法读取。")
    op.drop_column("saved_plans", "brand")
    op.drop_table("product_brands")
