"""Product-owned metadata for immutable image pixels."""

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AssetItem(Base):
    __tablename__ = "asset_items"
    __table_args__ = (
        Index("ix_asset_items_product_id_id", "product_id", "id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("cover_assets.id"), unique=True)
    name: Mapped[str]
    category: Mapped[str] = mapped_column(default="")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str]
