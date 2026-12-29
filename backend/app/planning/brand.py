"""Versioned, product-scoped defaults for new layouts. No external services."""

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from app.db import Database
from app.library.models import Product
from app.library.service import check_product
from app.writing.schemas import PositiveID

from .models import ProductBrand
from .visual import BrandSettings

router = APIRouter(prefix="/api/products/{product_id}/brand")


@router.get("")
def get_brand(product_id: PositiveID, db: Database) -> BrandSettings:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "找不到这个产品。")
    row = db.get(ProductBrand, product_id)
    if row:
        return BrandSettings.model_validate(row, from_attributes=True)
    try:
        return BrandSettings(version=0, name=product.name, font="sans", palette="pine")
    except ValidationError:
        # A product title may be longer or use characters unsuitable for the wordmark.
        return BrandSettings(version=0, name="", font="sans", palette="pine")


@router.post("")
def save_brand(product_id: PositiveID, data: BrandSettings, db: Database) -> BrandSettings:
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    row = db.get(ProductBrand, product_id)
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "品牌设置已变化，请重新打开策划窗口，核对后再保存。")
    if not row:
        row = ProductBrand(product_id=product_id)
        db.add(row)
    row.name = data.name
    row.font = data.font
    row.palette = data.palette
    row.version = data.version + 1
    db.commit()
    return BrandSettings.model_validate(row, from_attributes=True)
