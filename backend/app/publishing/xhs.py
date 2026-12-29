"""Prepare a Xiaohongshu handoff using only the approved, immutable local content."""

from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.review.covers import EXTENSION
from app.review.models import CoverAsset, Revision
from app.review.schemas import Expected
from app.review.service import approved


def require_materials(revision: Revision) -> None:
    if revision.channel != "小红书":
        raise HTTPException(409, "此功能仅适用于小红书稿件。")
    if not revision.title.strip() or not revision.body.strip() or revision.cover_id is None:
        raise HTTPException(409, "请补齐标题、正文和配图，保存并重新审核后再操作。")


def bundle(db: Session, product_id: int, run_id: int, body: Expected) -> bytes:
    revision = approved(db, product_id, run_id, body)
    require_materials(revision)
    ids = revision.image_ids
    title, content = revision.title, revision.body
    db.rollback()  # Immutable IDs freeze this snapshot. Release the write lock before packing.
    output = BytesIO()
    with ZipFile(output, "w") as package:
        package.writestr("title.txt", title)
        package.writestr("body.txt", content)
        for position, asset_id in enumerate(ids, start=1):
            mime, data = db.execute(
                select(CoverAsset.mime, CoverAsset.data).where(CoverAsset.id == asset_id)
            ).one()
            stem = "cover" if len(ids) == 1 else "01-cover" if position == 1 else f"{position:02}"
            package.writestr(f"{stem}.{EXTENSION[mime]}", data)
    return output.getvalue()
