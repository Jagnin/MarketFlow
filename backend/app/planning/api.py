from fastapi import APIRouter, HTTPException, Request

from app.db import Database
from app.writing import deepseek
from app.writing import service as writing
from app.writing.api import require_deepseek, writing_settings
from app.writing.schemas import Confirmation, PositiveID, Preview

from . import service
from .schemas import Brief, Plan, Save, Suggestion, Workspace

router = APIRouter(prefix="/api/products/{product_id}/review/{run_id}/plan")


@router.get("")
def workspace(
    request: Request,
    product_id: PositiveID,
    run_id: PositiveID,
    db: Database,
    revision: PositiveID | None = None,
) -> Workspace:
    plan = service.load(db, product_id, run_id, revision)
    return Workspace(enabled=bool(writing_settings(request).deepseek_key), plan=plan)


@router.post("/save")
def save(product_id: PositiveID, run_id: PositiveID, data: Save, db: Database) -> Plan:
    return service.save(db, product_id, run_id, data)


@router.post("/preview")
def preview(
    request: Request, product_id: PositiveID, run_id: PositiveID, data: Brief, db: Database
) -> Preview:
    settings = require_deepseek(request)
    item = service.prepare(db, product_id, run_id, data)
    budget = writing.budget(db, settings, writing.timestamp())
    writing.check_budget(budget, item.estimate)
    return Preview(
        ticket=request.app.state.plan_confirmations.issue(item, settings),
        model=deepseek.MODEL,
        messages=item.messages,
        estimate_micro=item.estimate,
        max_tokens=item.max_tokens,
        budget=budget,
    )


@router.post("/confirm")
def confirm(
    request: Request, product_id: PositiveID, run_id: PositiveID, body: Confirmation, db: Database
) -> Suggestion:
    settings = require_deepseek(request)
    if not body.confirm_charge:
        raise HTTPException(403, "请先确认本次外发内容和费用。")
    item = request.app.state.plan_confirmations.consume(body.ticket, settings)
    if item.product_id != product_id or item.run_id != run_id:
        raise HTTPException(409, "确认与当前产品或稿件不符，请重新预览。")
    return service.generate(db, item, settings)
