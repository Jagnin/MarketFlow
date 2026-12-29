"""All browser positions resolve within a locked revision, never as raw asset IDs."""

from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.catalog import register_ids
from app.writing.models import DraftRun

from . import read, service
from .models import CoverAsset, Revision
from .schemas import MAX_IMAGES, Layout, Manuscript


def at(db: Session, current: Revision, position: int) -> CoverAsset | None:
    ids = current.image_ids
    return db.get(CoverAsset, ids[position - 1]) if position <= len(ids) else None


def set_layout(image: CoverAsset, base: CoverAsset, captions: Layout) -> None:
    if (base.width, base.height) != (image.width, image.height):
        raise HTTPException(422, "排版结果与底图尺寸不一致。")
    image.origin = base.origin
    image.layout = [c.model_dump() for c in captions]


def distinct(assets: list[CoverAsset]) -> set[bytes]:
    digests = {sha256(asset.data).digest() for asset in assets}
    if len(digests) != len(assets):
        raise HTTPException(409, "所选文件包含重复图片，请检查后重新选择。")
    return digests


def store(
    db: Session, product_id: int, run: DraftRun, current: Revision, ids: list[int]
) -> Manuscript:
    register_ids(db, product_id, ids)
    service.append_revision(db, current, image_ids=ids)
    result = read.manuscript(db, product_id, run)
    db.commit()
    return result


def adopt(
    db: Session,
    product_id: int,
    run: DraftRun,
    current: Revision,
    assets: list[CoverAsset],
    *,
    position: int | None = None,
) -> Manuscript:
    """Omit position to append a whole batch, otherwise replace or append one image."""
    ids = current.image_ids
    if position is None:
        if current.channel != "小红书":
            raise HTTPException(409, "批量追加配图仅适用于小红书稿件。")
        position = len(ids) + 1
    elif position > len(ids) + 1:
        raise HTTPException(409, "不能跳过配图位置，请按顺序添加。")

    if position + len(assets) - 1 > MAX_IMAGES:
        raise HTTPException(409, f"每篇小红书稿件最多保存 {MAX_IMAGES} 张配图。")

    # Compare the final pixels' files, not names, client IDs or editable source images.
    digests = distinct(assets)
    same_size = select(CoverAsset.data).where(
        CoverAsset.id.in_(ids),
        CoverAsset.size.in_({asset.size for asset in assets}),
    )
    for data in db.scalars(same_size.execution_options(yield_per=1)):
        if sha256(data).digest() in digests:
            raise HTTPException(409, "此版已包含相同配图，请勿重复添加。")
    db.add_all(assets)
    db.flush()
    ids[position - 1 : position] = [asset.id for asset in assets]
    return store(db, product_id, run, current, ids)
