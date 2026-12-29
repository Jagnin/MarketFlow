from fastapi import APIRouter, HTTPException, Request

from app.config import Settings
from app.db import Database
from app.library.service import check_product

from . import deepseek, service
from .models import DraftRun
from .schemas import (
    Batch,
    BatchPreview,
    BatchResult,
    Confirmation,
    Desk,
    Draft,
    PositiveID,
    Preview,
    Selection,
)

router = APIRouter(prefix="/api/products/{product_id}/drafts")


def writing_settings(request: Request) -> Settings:
    state = request.app.state
    if not state.reload_writing:
        return state.settings
    try:
        updated = Settings.load()
    except ValueError:
        raise HTTPException(503, "本地配置有误，请核对 .env 中的模式、密钥格式和预算。") from None
    if updated.data_dir != state.settings.data_dir:
        raise HTTPException(409, "数据目录已变更，请重启 MarketFlow 后再写稿。")
    return updated


def require_deepseek(request: Request) -> Settings:
    settings = writing_settings(request)
    if not settings.deepseek_key:
        raise HTTPException(403, "DeepSeek 未配置，请先使用本地模板。")
    return settings


@router.get("")
def desk(request: Request, product_id: PositiveID, db: Database) -> Desk:
    check_product(db, product_id)
    settings = writing_settings(request)
    return Desk(
        enabled=bool(settings.deepseek_key),
        budget=service.budget(db, settings, service.timestamp()),
        drafts=[service.summary(run) for run in db.scalars(service.drafts_for(product_id))],
    )


@router.post("/template", status_code=201)
def template(product_id: PositiveID, selection: Selection, db: Database) -> Draft:
    return service.template(db, service.prepare(db, product_id, selection)).drafts[0]


@router.post("/batch/template", status_code=201)
def batch_template(product_id: PositiveID, selection: Batch, db: Database) -> BatchResult:
    return service.template(db, service.prepare(db, product_id, selection))


@router.post("/check-key")
def check_key(request: Request, product_id: PositiveID, db: Database):
    check_product(db, product_id)
    settings = require_deepseek(request)
    problem = deepseek.check_key(settings.deepseek_key)
    if problem:
        raise HTTPException(502, problem)
    return {"model": deepseek.MODEL}


def prepare_preview(
    request: Request, product_id: int, selection: Selection | Batch, db: Database
) -> BatchPreview:
    settings = require_deepseek(request)
    items = service.prepare(db, product_id, selection)
    budget = service.budget(db, settings, service.timestamp())
    estimate = sum(item.estimate for item in items)
    service.check_budget(budget, estimate)
    return BatchPreview(
        ticket=request.app.state.confirmations.issue(items, settings),
        model=deepseek.MODEL,
        messages=items[0].messages,
        additional=[item.messages for item in items[1:]],
        estimate_micro=estimate,
        max_tokens=deepseek.MAX_OUTPUT,
        budget=budget,
    )


@router.post("/preview")
def preview(
    request: Request, product_id: PositiveID, selection: Selection, db: Database
) -> Preview:
    return prepare_preview(request, product_id, selection, db)


@router.post("/batch/preview")
def batch_preview(
    request: Request, product_id: PositiveID, selection: Batch, db: Database
) -> BatchPreview:
    return prepare_preview(request, product_id, selection, db)


def paid(
    request: Request, product_id: int, body: Confirmation, db: Database, *, batch: bool
) -> BatchResult:
    settings = require_deepseek(request)
    if not body.confirm_charge:
        raise HTTPException(403, "请先确认本次外发内容和费用。")
    items = request.app.state.confirmations.take(body.ticket, product_id, settings, batch=batch)
    return service.generate(db, items, settings)


@router.post("/confirm", status_code=201)
def confirm(request: Request, product_id: PositiveID, body: Confirmation, db: Database) -> Draft:
    result = paid(request, product_id, body, db, batch=False)
    if result.error:
        raise HTTPException(502, result.error)
    return result.drafts[0]


@router.post("/batch/confirm")
def batch_confirm(
    request: Request, product_id: PositiveID, body: Confirmation, db: Database
) -> BatchResult:
    return paid(request, product_id, body, db, batch=True)


@router.get("/{draft_id}")
def get_draft(product_id: PositiveID, draft_id: PositiveID, db: Database) -> Draft:
    run = db.scalar(service.drafts_for(product_id).where(DraftRun.id == draft_id))
    if run is None:
        raise HTTPException(404, "在当前产品中找不到这份草稿。")
    return service.detail(db, run)
