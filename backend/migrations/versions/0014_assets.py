"""Index existing covers, gallery pages and their originals without copying pixels."""

import sqlalchemy as sa
from alembic import op

revision = "0014_assets"
down_revision = "0013_settings"
branch_labels = None
depends_on = None

_OWNERS = """
    WITH RECURSIVE slots(revision_id, asset_id) AS (
        SELECT id, cover_id FROM revisions WHERE cover_id IS NOT NULL
        UNION ALL
        SELECT revision_id, asset_id FROM revision_images
    ), owned(product_id, asset_id, first_seen) AS (
        SELECT d.product_id, s.asset_id, MIN(r.created_at)
        FROM slots s
        JOIN revisions r ON r.id = s.revision_id
        JOIN versions v ON v.id = r.version_id
        JOIN documents d ON d.id = v.document_id
        GROUP BY d.product_id, s.asset_id
        UNION
        SELECT o.product_id, a.source_id, o.first_seen
        FROM owned o JOIN cover_assets a ON a.id = o.asset_id
        WHERE a.source_id IS NOT NULL
    ), defaults AS (
        SELECT o.product_id, a.id AS asset_id,
               (CASE WHEN a.source_id IS NULL THEN '配图 #' ELSE '排版成图 #' END) || a.id AS name,
               MIN(o.first_seen) AS created_at
        FROM owned o JOIN cover_assets a ON a.id = o.asset_id
        GROUP BY o.product_id, a.id
    )
"""


def upgrade() -> None:
    op.create_table(
        "asset_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False),
        sa.Column("asset_id", sa.Integer, sa.ForeignKey("cover_assets.id"), nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.UniqueConstraint("asset_id"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_asset_items_product_id_id", "asset_items", ["product_id", "id"])
    # A single asset can occur in many revisions. Keep its first adoption time.
    # The unique key rejects inconsistent ownership instead of sharing across products.
    op.execute(
        _OWNERS
        + """
        INSERT INTO asset_items (product_id, asset_id, name, category, version, created_at)
        SELECT product_id, asset_id, name, '', 1, created_at
        FROM defaults ORDER BY created_at, asset_id
    """
    )


def downgrade() -> None:
    # Only automatically registered manuscript assets can be reconstructed.
    changed = sa.text(
        _OWNERS
        + """
        SELECT 1 FROM asset_items i
        LEFT JOIN defaults d ON d.product_id=i.product_id AND d.asset_id=i.asset_id
        WHERE d.asset_id IS NULL OR i.version<>1 OR i.name<>d.name OR i.category<>''
        LIMIT 1
    """
    )
    if op.get_bind().scalar(changed):
        raise RuntimeError("素材库仍有独立图片或自定义信息，回退会丢失素材归属、名称和分类。")
    op.drop_table("asset_items")
