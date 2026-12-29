"""Local preview, explicit adoption and revision-bound export of ordered stills."""

import hashlib
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from PIL import Image
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.art import engine
from app.db import Database
from app.jobs import submission
from app.jobs.runtime import Outcome, Work
from app.system.preferences import effective_settings, load_base, snapshot
from app.writing.schemas import PositiveID

from . import gallery, read, service
from .models import CoverAsset, Revision
from .schemas import MAX_IMAGES, Expected, Manuscript, Order, Position

router = APIRouter(prefix="/api/products/{product_id}/review/{run_id}")
MAX_COVER_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
EXTENSION = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


class Drawing(Expected):
    prompt: str = Field(
        min_length=1, max_length=600, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+$"
    )
    shape: Literal["square", "wide", "portrait", "vertical"]


def inspect_image(data: bytes) -> CoverAsset:
    if len(data) > MAX_COVER_BYTES:
        raise HTTPException(413, "图片不能超过 10 MiB。")
    try:
        with Image.open(BytesIO(data), formats=list(MIME)) as image:
            width, height = image.size
            mime = MIME[image.format]
            if width * height > MAX_PIXELS:
                raise HTTPException(413, "图片不能超过 1600 万像素。")
            if getattr(image, "n_frames", 1) != 1:
                raise HTTPException(422, "暂时只支持单帧静态配图。")
            image.verify()
        # verify() does not decode all formats. Require a complete pixel stream as well.
        with Image.open(BytesIO(data), formats=list(MIME)) as image:
            image.load()
            if image.getexif().get(274) in (5, 6, 7, 8):  # Match the displayed orientation.
                width, height = height, width
    except Image.DecompressionBombError, OSError, SyntaxError, ValueError, EOFError, OverflowError:
        raise HTTPException(422, "无法读取图片，请选择有效的 PNG、JPEG 或 WebP。") from None
    return CoverAsset(
        mime=mime, width=width, height=height, size=len(data), data=data, origin="upload"
    )


def picture(data: bytes, mime: str, name: str | None = None) -> Response:
    disposition = f'attachment; filename="{name}"' if name else "inline"
    return Response(
        data,
        media_type=mime,
        headers={"Content-Disposition": disposition, "Cross-Origin-Resource-Policy": "same-origin"},
    )


@router.get("/cover/status")
def status(request: Request, product_id: PositiveID, run_id: PositiveID, db: Database):
    read.get_run(db, product_id, run_id)
    allowed = effective_settings(request, db).local_art
    return {"enabled": allowed, "installed": allowed and engine.installed()}


@router.post("/cover/generate")
def generate(
    request: Request, product_id: PositiveID, run_id: PositiveID, body: Drawing, db: Database
):
    original = request.app.state.settings
    reload = request.app.state.reload_writing
    if not effective_settings(request, db).local_art:
        raise HTTPException(403, "本机绘图已停用。")
    if not body.prompt.strip():
        raise HTTPException(422, "请填写画面描述。")
    receipts = request.app.state.art_receipts

    def validate(session: Session) -> None:
        service.lock_current(session, product_id, run_id, body)
        session.rollback()  # Never block SQLite writers during inference.

    def draw(session: Session) -> Response:
        base = load_base(original, reload)
        service.lock_current(session, product_id, run_id, body)
        if not snapshot(session, base).effective.local_art:
            raise HTTPException(403, "本机绘图已停用。")
        session.rollback()
        data = engine.generate(body.prompt, body.shape)
        image = inspect_image(data)
        if image.mime != "image/png" or (image.width, image.height) != engine.SIZES[body.shape]:
            raise HTTPException(502, "本机绘图结果与预期尺寸或格式不符。")
        validate(session)
        receipts.append((product_id, run_id, body.revision, hashlib.sha256(data).digest()))
        return picture(data, image.mime)

    def prepare() -> Work:
        validate(db)

        def run(session: Session, _job_id: int) -> Outcome:
            return Outcome("本机配图已生成，尚未采用。", draw(session))

        return Work("image", run, run_id=run_id, revision=body.revision)

    if submission.background(request):
        return submission.submit(request, db, product_id, body, prepare)
    return draw(db)


@router.post("/cover")
def attach(
    request: Request,
    product_id: PositiveID,
    run_id: PositiveID,
    db: Database,
    file: UploadFile,
    revision: Annotated[int, Form(gt=0, le=2**63 - 1)],
    event_id: Annotated[int, Form(ge=0, le=2**63 - 1)],
    position: Position = 1,
) -> Manuscript:
    asset = uploaded(request, product_id, run_id, revision, file)
    expected = Expected(revision=revision, event_id=event_id)
    run, current, _ = service.lock_current(db, product_id, run_id, expected)
    return gallery.adopt(db, product_id, run, current, [asset], position=position)


def uploaded(
    request: Request, product_id: int, run_id: int, revision: int, file: UploadFile
) -> CoverAsset:
    data = file.file.read(MAX_COVER_BYTES + 1)
    asset = inspect_image(data)
    key = (product_id, run_id, revision, hashlib.sha256(data).digest())
    if key in request.app.state.art_receipts:
        asset.origin = "local"
    return asset


def rendered(file: UploadFile) -> CoverAsset:
    image = inspect_image(file.file.read(MAX_COVER_BYTES + 1))
    if image.mime != "image/png":
        raise HTTPException(422, "排版后的配图应为 PNG。")
    return image


@router.post("/cover/batch")
def batch(
    request: Request,
    product_id: PositiveID,
    run_id: PositiveID,
    db: Database,
    files: Annotated[list[UploadFile], File(min_length=1, max_length=MAX_IMAGES)],
    revision: Annotated[int, Form(gt=0, le=2**63 - 1)],
    event_id: Annotated[int, Form(ge=0, le=2**63 - 1)],
) -> Manuscript:
    # Decode the complete batch before taking SQLite's write lock.
    assets = [uploaded(request, product_id, run_id, revision, file) for file in files]
    expected = Expected(revision=revision, event_id=event_id)
    run, current, _ = service.lock_current(db, product_id, run_id, expected)
    return gallery.adopt(db, product_id, run, current, assets)


@router.post("/cover/order")
def reorder(product_id: PositiveID, run_id: PositiveID, body: Order, db: Database) -> Manuscript:
    run, current, _ = service.lock_current(db, product_id, run_id, body)
    ids = current.image_ids
    if current.channel != "小红书" or len(ids) < 2:
        raise HTTPException(409, "仅小红书多图稿件可以调整顺序。")
    if sorted(body.order) != list(range(1, len(ids) + 1)):
        raise HTTPException(422, "排序需要包含当前版本的每张配图，且不能重复。")
    ordered = [ids[position - 1] for position in body.order]
    if ordered == ids:
        raise HTTPException(409, "配图顺序没有变化。")
    return gallery.store(db, product_id, run, current, ordered)


@router.post("/cover/remove")
def remove(
    product_id: PositiveID, run_id: PositiveID, body: Expected, db: Database, position: Position = 1
) -> Manuscript:
    run, current, _ = service.lock_current(db, product_id, run_id, body)
    ids = current.image_ids
    if position > len(ids):
        raise HTTPException(409, "当前稿件没有这张配图。")
    ids.pop(position - 1)
    return gallery.store(db, product_id, run, current, ids)


@router.get("/versions/{revision}/cover")
def view(
    product_id: PositiveID,
    run_id: PositiveID,
    revision: PositiveID,
    db: Database,
    original: bool = False,
    position: Position = 1,
):
    run = read.get_run(db, product_id, run_id)
    version = db.scalar(
        select(Revision).where(Revision.run_id == run.id, Revision.number == revision)
    )
    cover = gallery.at(db, version, position) if version else None
    if not cover:
        raise HTTPException(404, "找不到本版配图。")
    if original and cover.source_id:
        cover = db.get(CoverAsset, cover.source_id)
    return picture(cover.data, cover.mime)


@router.post("/cover/export")
def export(
    product_id: PositiveID, run_id: PositiveID, body: Expected, db: Database, position: Position = 1
):
    rev = service.approved(db, product_id, run_id, body)
    asset = gallery.at(db, rev, position)
    if not asset:
        raise HTTPException(404, "本版没有配图。")
    suffix = f"-{position:02}" if rev.pages else ""
    name = f"marketflow-{run_id}-v{rev.number}{suffix}.{EXTENSION[asset.mime]}"
    return picture(asset.data, asset.mime, name)
