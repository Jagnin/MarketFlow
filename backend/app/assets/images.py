"""Lightweight browsing and lookup. No image bytes are selected for the grid."""

from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session

from app.review.models import CoverAsset, Revision, RevisionImage
from app.writing.schemas import PositiveID

from .catalog import Reference, references
from .models import AssetItem

PAGE_SIZE = 16
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
Category = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=24, pattern=r"^[^\x00-\x1f\x7f]*$")
]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(default="", max_length=80)
    origin: Literal["local", "upload"] | None = None
    kind: Literal["typeset", "plain"] | None = None
    category: Category | None = None
    usage: Literal["used", "unused"] | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: PositiveID
    name: Label
    category: Category


class Removal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: PositiveID
    confirmed: bool


class ImageInfo(BaseModel):
    id: int
    version: int
    name: str
    category: str
    origin: Literal["local", "upload"]
    created_at: str
    width: int
    height: int
    size: int
    typeset: bool
    used: bool


class Detail(ImageInfo):
    references: list[Reference]


class Page(BaseModel):
    total: int
    total_bytes: int
    unused: int
    categories: list[str]
    matches: int
    page: int
    pages: int
    items: list[ImageInfo]


def in_use():
    """Protect the full history, including all bases behind the rendered images."""
    ids = union_all(
        select(Revision.cover_id).where(Revision.cover_id.is_not(None)),
        select(RevisionImage.asset_id),
        select(CoverAsset.source_id).where(CoverAsset.source_id.is_not(None)),
    )
    return AssetItem.asset_id.in_(ids)


def _rows(product_id: int):
    return (
        select(
            AssetItem.id,
            AssetItem.version,
            AssetItem.name,
            AssetItem.category,
            AssetItem.created_at,
            CoverAsset.origin,
            CoverAsset.width,
            CoverAsset.height,
            CoverAsset.size,
            CoverAsset.source_id.is_not(None).label("typeset"),
            in_use().label("used"),
        )
        .join(CoverAsset, AssetItem.asset_id == CoverAsset.id)
        .where(AssetItem.product_id == product_id)
    )


def page(db: Session, product_id: int, filters: Filters) -> Page:
    all_items = _rows(product_id)
    rows = all_items.subquery()
    total, size, unused = db.execute(
        select(func.count(), func.sum(rows.c.size), func.count().filter(~rows.c.used))
    ).one()
    categories = db.scalars(
        select(AssetItem.category)
        .where(AssetItem.product_id == product_id, AssetItem.category != "")
        .distinct()
        .order_by(AssetItem.category)
    ).all()
    filtered = all_items
    if q := filters.q.strip():
        if q.startswith("#") and q[1:].isdecimal() and int(q[1:]) < 2**63:
            filtered = filtered.where(AssetItem.id == int(q[1:]))
        else:
            filtered = filtered.where(
                AssetItem.name.contains(q, autoescape=True)
                | AssetItem.category.contains(q, autoescape=True)
            )
    if filters.category is not None:
        filtered = filtered.where(AssetItem.category == filters.category)
    if filters.origin:
        filtered = filtered.where(CoverAsset.origin == filters.origin)
    if filters.kind:
        filtered = filtered.where(
            CoverAsset.source_id.is_not(None)
            if filters.kind == "typeset"
            else CoverAsset.source_id.is_(None)
        )
    if filters.usage:
        filtered = filtered.where(in_use() if filters.usage == "used" else ~in_use())
    matches = db.scalar(select(func.count()).select_from(filtered.subquery()))
    pages = max(1, (matches + PAGE_SIZE - 1) // PAGE_SIZE)
    current = min(filters.page, pages)
    batch = (
        filtered.order_by(AssetItem.id.desc()).limit(PAGE_SIZE).offset((current - 1) * PAGE_SIZE)
    )
    return Page(
        total=total,
        total_bytes=size or 0,
        unused=unused,
        categories=categories,
        matches=matches,
        page=current,
        pages=pages,
        items=[ImageInfo.model_validate(row) for row in db.execute(batch).mappings()],
    )


def lookup(db: Session, product_id: int, item_id: int, version: int | None = None) -> AssetItem:
    item = db.scalar(
        select(AssetItem).where(AssetItem.id == item_id, AssetItem.product_id == product_id)
    )
    if not item:
        raise HTTPException(404, "当前项目中找不到这张素材。")
    if version is not None and item.version != version:
        raise HTTPException(409, "素材信息已变化，请刷新后重新核对。")
    return item


def detail(db: Session, item: AssetItem) -> Detail:
    info = db.execute(_rows(item.product_id).where(AssetItem.id == item.id)).mappings().one()
    usage = references(db, item.product_id, [item.asset_id])
    return Detail(**info, references=usage[item.asset_id])
