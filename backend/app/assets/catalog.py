"""Register adopted images and resolve all historical uses without loading image bytes."""

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, insert, literal, select, union_all
from sqlalchemy.orm import Session, aliased

from app.library.models import Document, Version
from app.review.models import CoverAsset, Revision, RevisionImage
from app.writing.service import timestamp

from .models import AssetItem


class Reference(BaseModel):
    run_id: int
    revision: int
    position: int
    title: str
    current: bool
    original: bool


def register(db: Session, product_id: int, assets: list[CoverAsset]) -> None:
    """Call after flushing the images, inside the same transaction as their adoption."""
    register_ids(db, product_id, [asset.id for asset in assets])


def register_ids(db: Session, product_id: int, asset_ids: list[int]) -> None:
    if not asset_ids:
        return
    # Include editable originals even when they have never been displayed directly.
    images = (
        select(CoverAsset.id, CoverAsset.source_id)
        .where(CoverAsset.id.in_(asset_ids))
        .cte("images", recursive=True)
    )
    images = images.union(
        select(CoverAsset.id, CoverAsset.source_id).join(
            images, CoverAsset.id == images.c.source_id
        )
    )
    query = select(images, AssetItem.product_id).outerjoin(
        AssetItem, AssetItem.asset_id == images.c.id
    )
    rows = db.execute(query).all()
    if not set(asset_ids) <= {row.id for row in rows} or any(
        row.product_id is not None and row.product_id != product_id for row in rows
    ):
        raise HTTPException(404, "当前项目下找不到所选素材。")

    now = timestamp()
    new = [
        {
            "product_id": product_id,
            "asset_id": row.id,
            "name": ("排版成图 #" if row.source_id else "配图 #") + str(row.id),
            "created_at": now,
        }
        for row in rows
        if row.product_id is None
    ]
    if new:
        db.execute(insert(AssetItem), new)


def references(db: Session, product_id: int, asset_ids: list[int]) -> dict[int, list[Reference]]:
    """Count direct placements and uses as a typesetting source, including old versions."""
    result: dict[int, list[Reference]] = {key: [] for key in asset_ids}
    if not asset_ids:
        return result

    links = (
        select(AssetItem.asset_id.label("target"), AssetItem.asset_id.label("image"))
        .where(AssetItem.product_id == product_id, AssetItem.asset_id.in_(asset_ids))
        .cte("links", recursive=True)
    )
    links = links.union(
        select(links.c.target, CoverAsset.id).join(
            CoverAsset, CoverAsset.source_id == links.c.image
        )
    )
    slots = union_all(
        select(
            Revision.id.label("revision_id"),
            Revision.cover_id.label("asset_id"),
            literal(1).label("position"),
        ).where(Revision.cover_id.is_not(None)),
        select(RevisionImage.revision_id, RevisionImage.asset_id, RevisionImage.position),
    ).subquery()
    sibling = aliased(Revision)
    latest = (
        select(func.max(sibling.number))
        .where(sibling.run_id == Revision.run_id)
        .correlate(Revision)
        .scalar_subquery()
    )
    query = (
        select(
            links.c.target,
            Revision.run_id,
            Revision.number.label("revision"),
            slots.c.position,
            Revision.title,
            (Revision.number == latest).label("current"),
            (links.c.target != links.c.image).label("original"),
        )
        .select_from(links)
        .join(slots, slots.c.asset_id == links.c.image)
        .join(Revision, Revision.id == slots.c.revision_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .where(Document.product_id == product_id)
        .order_by(Revision.run_id.desc(), Revision.number.desc(), slots.c.position)
    )
    for row in db.execute(query):
        result[row.target].append(Reference.model_validate(row, from_attributes=True))
    return result
