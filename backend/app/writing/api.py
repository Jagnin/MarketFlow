from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.config import Settings
from app.db import Database
from app.events.failures import model_failure
from app.jobs import submission
from app.jobs import writing as tasks
from app.library.service import check_product
from app.providers import client
from app.providers.catalog import MAX_OUTPUT
from app.system.preferences import effective_settings

from . import service
from .confirmations import check_prompts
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


def require_provider(request: Request, db: Database, *, planning: bool = False) -> Settings:
    settings = effective_settings(request, db)
    if not settings.target(planning=planning).enabled:
        raise HTTPException(403, "当前任务的模型未配置或已停用，请检查系统设置。")
    return settings


@router.get("")
def desk(request: Request, product_id: PositiveID, db: Database) -> Desk:
    check_product(db, product_id)
    settings = effective_settings(request, db)
    return Desk(
        enabled=settings.target().enabled,
        provider=settings.target().public(),
        budget=service.budget(db, settings, service.timestamp()),
        drafts=[service.summary(run) for run in db.scalars(service.drafts_for(product_id))],
    )


@router.post("/template", status_code=201, response_model=Draft)
def template(request: Request, product_id: PositiveID, selection: Selection, db: Database):
    if submission.background(request):
        return submission.submit(
            request, db, product_id, selection, lambda: tasks.template(db, product_id, selection)
        )
    return service.template(db, service.prepare(db, product_id, selection)).drafts[0]


@router.post("/batch/template", status_code=201, response_model=BatchResult)
def batch_template(request: Request, product_id: PositiveID, selection: Batch, db: Database):
    if submission.background(request):
        return submission.submit(
            request, db, product_id, selection, lambda: tasks.template(db, product_id, selection)
        )
    return service.template(db, service.prepare(db, product_id, selection))


@router.post("/check-key")
def check_key(request: Request, product_id: PositiveID, db: Database):
    check_product(db, product_id)
    provider = require_provider(request, db).target()
    # Legacy clients consented only to a request to DeepSeek's fixed host.
    if provider.id != "deepseek":
        raise HTTPException(403, "请在系统设置中确认所选供应商的地址并查询模型列表。")
    db.rollback()
    problem = client.check_model(provider)
    if problem:
        raise HTTPException(502, problem)
    return {"model": provider.model}


def prepare_preview(
    request: Request, product_id: int, selection: Selection | Batch, db: Database
) -> BatchPreview:
    settings = require_provider(request, db)
    provider = settings.target()
    items = service.prepare(db, product_id, selection, provider)
    budget = service.budget(db, settings, service.timestamp())
    estimate = sum(item.estimate for item in items)
    service.check_budget(budget, estimate)
    return BatchPreview(
        ticket=request.app.state.confirmations.issue(items, settings),
        model=provider.model,
        provider=provider.public(),
        messages=items[0].messages,
        prompt_labels=[item.label() for item in items],
        additional=[item.messages for item in items[1:]],
        estimate_micro=estimate,
        max_tokens=MAX_OUTPUT,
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
) -> BatchResult | JSONResponse:
    def authorize():
        settings = require_provider(request, db)
        if not body.confirm_charge:
            raise HTTPException(403, "请先确认本次外发内容和费用。")
        items = request.app.state.confirmations.take(body.ticket, product_id, settings, batch=batch)
        check_prompts(db, items)
        return items, settings

    if submission.background(request):

        def prepare():
            items, settings = authorize()
            return tasks.paid(items, settings, request.app.state.reload_writing)

        return submission.submit(request, db, product_id, body, prepare)
    items, settings = authorize()
    result = service.generate(db, items, settings)
    if batch and result.error:
        request.state.event_code = model_failure(502, result.error)
    return result


@router.post("/confirm", status_code=201, response_model=Draft)
def confirm(request: Request, product_id: PositiveID, body: Confirmation, db: Database):
    result = paid(request, product_id, body, db, batch=False)
    if isinstance(result, JSONResponse):
        return result
    if result.error:
        raise HTTPException(502, result.error)
    return result.drafts[0]


@router.post("/batch/confirm", response_model=BatchResult)
def batch_confirm(request: Request, product_id: PositiveID, body: Confirmation, db: Database):
    return paid(request, product_id, body, db, batch=True)


@router.get("/{draft_id}")
def get_draft(product_id: PositiveID, draft_id: PositiveID, db: Database) -> Draft:
    run = db.scalar(service.drafts_for(product_id).where(DraftRun.id == draft_id))
    if run is None:
        raise HTTPException(404, "在当前产品中找不到这份草稿。")
    return service.detail(db, run)
