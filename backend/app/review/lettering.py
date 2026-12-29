"""Keep editable type separate from the immutable, reviewed output pixels."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from pydantic import TypeAdapter, ValidationError

from app.art import ocr
from app.db import Database
from app.writing.schemas import PositiveID

from . import gallery, read, series, service
from .covers import MAX_COVER_BYTES, inspect_image, rendered, uploaded
from .models import CoverAsset
from .schemas import Expected, Layout, Manuscript, Position

router = APIRouter(prefix="/api/products/{product_id}/review/{run_id}/cover")
router.include_router(series.router)
layouts = TypeAdapter(Layout)


@router.post("/scan")
def scan(product_id: PositiveID, run_id: PositiveID, file: UploadFile, db: Database) -> ocr.Scan:
    read.get_run(db, product_id, run_id)
    db.rollback()
    data = file.file.read(MAX_COVER_BYTES + 1)
    inspect_image(data)
    return ocr.recognize(data)


@router.post("/typeset")
def typeset(
    request: Request,
    product_id: PositiveID,
    run_id: PositiveID,
    db: Database,
    file: UploadFile,
    revision: Annotated[int, Form(gt=0, le=2**63 - 1)],
    event_id: Annotated[int, Form(ge=0, le=2**63 - 1)],
    layout: Annotated[str, Form(max_length=4096)],
    source: UploadFile | None = None,
    position: Position = 1,
) -> Manuscript:
    try:
        captions = layouts.validate_json(layout)
    except ValidationError:
        raise HTTPException(422, "请检查封面文字、样式和位置。") from None

    image = rendered(file)
    base = uploaded(request, product_id, run_id, revision, source) if source else None
    expected = Expected(revision=revision, event_id=event_id)
    run, current, _ = service.lock_current(db, product_id, run_id, expected)
    previous = gallery.at(db, current, position)
    if captions[0].design is not None:
        # Keep the snapshot that produced these pixels, even after a gallery reorder.
        # A single-page edit may replace the text or switch back to ordinary lettering.
        original = previous.layout if previous else None
        if (
            source
            or not original
            or len(original) != 2
            or any(
                c.model_dump() != old | {"text": c.text}
                for c, old in zip(captions, original, strict=True)
            )
        ):
            raise HTTPException(409, "品牌版式只可校正文字。请在图文策划中重新设置版式。")
    if base:
        db.add(base)
        db.flush()
    elif previous:
        # Never accept asset IDs from the browser. Always resolve through this revision.
        base = db.get(CoverAsset, previous.source_id) if previous.source_id else previous
    else:
        raise HTTPException(409, "当前稿件没有底图，请先生成或导入。")

    gallery.set_layout(image, base, captions)
    image.source_id = base.id
    return gallery.adopt(db, product_id, run, current, [image], position=position)


@router.post("/restore")
def restore(
    product_id: PositiveID, run_id: PositiveID, body: Expected, db: Database, position: Position = 1
) -> Manuscript:
    run, current, _ = service.lock_current(db, product_id, run_id, body)
    asset = gallery.at(db, current, position)
    if not asset or not asset.source_id:
        raise HTTPException(409, "本版没有可以恢复的底图。")
    original = db.get(CoverAsset, asset.source_id)
    return gallery.adopt(db, product_id, run, current, [original], position=position)
