"""Image library. Only scoped catalog entries cross the API, never raw cover IDs."""

from io import BytesIO
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile
from PIL import Image, ImageOps
from sqlalchemy import select, text

from app.db import Database
from app.library.service import check_product
from app.review import gallery, service
from app.review.covers import MAX_COVER_BYTES, inspect_image, picture
from app.review.models import CoverAsset
from app.review.schemas import Expected, Manuscript, Position
from app.writing.schemas import PositiveID

from . import images
from .catalog import register
from .images import Category, Change, Detail, Filters, Label, Page, Removal, lookup
from .models import AssetItem

router = APIRouter(prefix="/api/products/{product_id}/assets/images")
# Keep a grid of large originals from decoding all at once on a laptop.
_thumbnail_slots = BoundedSemaphore(2)


class Reuse(Expected):
    run_id: PositiveID
    version: PositiveID
    position: Position


@router.get("")
def browse(product_id: PositiveID, db: Database, filters: Annotated[Filters, Query()]) -> Page:
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    return images.page(db, product_id, filters)


@router.get("/{item_id}")
def inspect(product_id: PositiveID, item_id: PositiveID, db: Database) -> Detail:
    db.execute(text("BEGIN"))
    return images.detail(db, lookup(db, product_id, item_id))


@router.get("/{item_id}/preview")
def preview(
    product_id: PositiveID, item_id: PositiveID, db: Database, thumbnail: bool = False
) -> Response:
    # Resolve owner and bytes atomically. Never expose the underlying filename or path.
    row = db.execute(
        select(CoverAsset.data, CoverAsset.mime)
        .join(AssetItem, AssetItem.asset_id == CoverAsset.id)
        .where(AssetItem.id == item_id, AssetItem.product_id == product_id)
    ).one_or_none()
    if not row:
        raise HTTPException(404, "当前项目中找不到这张素材。")
    db.rollback()
    if not thumbnail:
        return picture(row.data, row.mime)
    output = BytesIO()
    with _thumbnail_slots, Image.open(BytesIO(row.data)) as source:
        source.thumbnail((420, 320), Image.Resampling.LANCZOS)
        ImageOps.exif_transpose(source).convert("RGBA").save(output, "WEBP", quality=83)
    return picture(output.getvalue(), "image/webp")


@router.post("", status_code=201)
def upload(
    product_id: PositiveID,
    db: Database,
    file: UploadFile,
    name: Annotated[Label, Form()],
    category: Annotated[Category, Form()] = "",
) -> Detail:
    # Decode and validate before locking. A duplicate in another product remains private.
    image = inspect_image(file.file.read(MAX_COVER_BYTES + 1))
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    duplicate = db.scalar(
        select(AssetItem.id)
        .join(CoverAsset, AssetItem.asset_id == CoverAsset.id)
        .where(
            AssetItem.product_id == product_id,
            CoverAsset.size == image.size,
            CoverAsset.data == image.data,
        )
        .limit(1)
    )
    if duplicate is not None:
        raise HTTPException(409, f"相同文件已在素材库中，请搜索 #{duplicate} 直接复用。")
    db.add(image)
    db.flush()
    register(db, product_id, [image])
    item = db.scalars(select(AssetItem).where(AssetItem.asset_id == image.id)).one()
    item.name, item.category = name, category
    result = images.detail(db, item)
    db.commit()
    return result


@router.post("/{item_id}/edit")
def edit(product_id: PositiveID, item_id: PositiveID, body: Change, db: Database) -> Detail:
    db.execute(text("BEGIN IMMEDIATE"))
    item = lookup(db, product_id, item_id, body.version)
    if (body.name, body.category) != (item.name, item.category):
        item.name, item.category = body.name, body.category
        item.version += 1
    result = images.detail(db, item)
    db.commit()
    return result


@router.post("/{item_id}/delete", status_code=204)
def remove(product_id: PositiveID, item_id: PositiveID, body: Removal, db: Database) -> Response:
    if not body.confirmed:
        raise HTTPException(422, "请确认永久删除这张未使用的图片。")
    db.execute(text("BEGIN IMMEDIATE"))
    item = lookup(db, product_id, item_id, body.version)
    # The displayed usage count can be stale. Check again under the same lock as reuse.
    if db.scalar(select(images.in_use()).where(AssetItem.id == item.id)):
        raise HTTPException(409, "素材仍被稿件、历史版本或排版成图引用，不能删除。")
    db.delete(item)
    db.flush()
    db.delete(db.get(CoverAsset, item.asset_id))
    db.commit()
    return Response(status_code=204)


@router.post("/{item_id}/reuse")
def reuse(product_id: PositiveID, item_id: PositiveID, body: Reuse, db: Database) -> Manuscript:
    run, current, _ = service.lock_current(db, product_id, body.run_id, body)
    item = lookup(db, product_id, item_id, body.version)
    asset = db.get(CoverAsset, item.asset_id)
    # Reuse the immutable row and the ordinary duplicate/position/review checks.
    return gallery.adopt(db, product_id, run, current, [asset], position=body.position)
