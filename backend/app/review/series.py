"""Adopt an ordered set of editable pages in a single review revision."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.assets.catalog import register
from app.db import Database
from app.planning.schemas import Plan
from app.planning.service import copy_plan
from app.planning.visual import Design
from app.writing.schemas import PositiveID

from . import gallery, read, service
from .covers import rendered, uploaded
from .models import CoverAsset
from .schemas import MAX_IMAGES, Expected, Layout, Manuscript

router = APIRouter()
page_layouts = TypeAdapter(Annotated[list[Layout], Field(min_length=1, max_length=MAX_IMAGES)])


class SeriesForm(Expected):
    # Form scalar fields arrive as strings. Keep the confirmation literal and forbid asset IDs.
    model_config = ConfigDict(extra="forbid", strict=False)
    replace: Literal["false", "true"]
    plan_version: PositiveID | None = None
    layouts: str = Field(max_length=4096 * MAX_IMAGES)
    sources: list[UploadFile] = Field(min_length=1, max_length=MAX_IMAGES)
    files: list[UploadFile] = Field(min_length=1, max_length=MAX_IMAGES)


async def unambiguous(request: Request) -> None:
    form = await request.form()
    scalars = SeriesForm.model_fields.keys() - {"sources", "files"}
    if form.get("plan_version") == "" or any(len(form.getlist(key)) > 1 for key in scalars):
        raise HTTPException(422, "请逐项确认稿件版本、排版信息和替换选项。")


def expected_design(plan: Plan, index: int) -> Design | None:
    """Resolve the saved plan, never the product's mutable brand defaults."""
    page = plan.pages[index]
    if plan.brand is None or page.variant == "classic":
        return None
    total = len(plan.pages)
    variant = page.variant
    if variant in (None, "auto"):
        if index == 0:
            variant = "cover"
        elif index == total - 1:
            variant = "summary"
        else:
            variant = "knowledge" if page.points else "step"
    return Design(
        brand=plan.brand,
        index=index,
        total=total,
        variant=variant,
        points=(page.points or []) if variant == "knowledge" else [],
    )


def reuse_originals(db: Session, ids: list[int], bases: list[CoverAsset]) -> None:
    """Only trust originals already attached at this position in the locked revision."""
    for index, (asset_id, candidate) in enumerate(zip(ids, bases, strict=False)):
        current = db.get(CoverAsset, asset_id)
        original = db.get(CoverAsset, current.source_id) if current.source_id else current
        if original.size == candidate.size and original.data == candidate.data:
            bases[index] = original


@router.post("/series", dependencies=[Depends(unambiguous)])
def adopt_series(
    request: Request,
    product_id: PositiveID,
    run_id: PositiveID,
    db: Database,
    form: Annotated[SeriesForm, Form(media_type="multipart/form-data")],
) -> Manuscript:
    try:
        layouts = page_layouts.validate_json(form.layouts)
    except ValidationError:
        raise HTTPException(422, "请检查每张图的文字、样式和位置。") from None
    if not len(form.sources) == len(form.files) == len(layouts):
        raise HTTPException(422, "底图、排版成图和文字布局必须按顺序一一对应。")
    if any(len(layout) != 2 for layout in layouts):
        raise HTTPException(422, "每张策划图都应包含两处文字。")
    if form.plan_version is None and any(layout[0].design for layout in layouts):
        raise HTTPException(409, "采用品牌版式前请先保存并核对图文策划。")

    # Decode and check every page before acquiring SQLite's write lock.
    bases = [uploaded(request, product_id, run_id, form.revision, f) for f in form.sources]
    images = [rendered(f) for f in form.files]
    gallery.distinct(bases + images)

    run, current, _ = service.lock_current(db, product_id, run_id, form)
    if current.channel != "小红书":
        raise HTTPException(409, "整组采用仅适用于小红书稿件。")
    ids = current.image_ids
    if bool(ids) != (form.replace == "true"):
        raise HTTPException(409, "请核对当前稿件的配图，已有配图须明确确认整组替换。")
    if len(ids) == len(images) and all(
        db.get(CoverAsset, asset_id).data == image.data
        for asset_id, image in zip(ids, images, strict=True)
    ):
        raise HTTPException(409, "整组配图没有变化，请勿重复采用。")

    if form.plan_version is not None:
        reuse_originals(db, ids, bases)
    for image, base, layout in zip(images, bases, layouts, strict=True):
        gallery.set_layout(image, base, layout)
    db.add_all(bases)
    db.flush()
    for image, base in zip(images, bases, strict=True):
        image.source_id = base.id
    db.add_all(images)
    db.flush()
    register(db, product_id, images)
    new = service.append_revision(db, current, image_ids=[image.id for image in images])
    if form.plan_version is not None:
        plan = copy_plan(db, current, new, form.plan_version)
        if [(p.heading, p.caption) for p in plan.pages] != [(a.text, b.text) for a, b in layouts]:
            raise HTTPException(409, "成图的张数、顺序或文字与已保存的策划不一致，请重新核对。")
        for index, (heading, _) in enumerate(layouts):
            if heading.design != expected_design(plan, index):
                raise HTTPException(409, f"第 {index + 1} 张的品牌、版式或要点与已保存的策划不符。")
    result = read.manuscript(db, product_id, run)
    db.commit()
    return result
