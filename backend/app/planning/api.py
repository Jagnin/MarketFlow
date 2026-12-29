from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Database
from app.jobs import submission
from app.jobs.runtime import Outcome, Work
from app.system.preferences import effective_settings
from app.writing import service as writing
from app.writing.api import require_provider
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
    provider = effective_settings(request, db).target(planning=True)
    return Workspace(
        enabled=provider.enabled,
        provider=provider.public() if provider.enabled else None,
        plan=plan,
    )


@router.post("/save")
def save(product_id: PositiveID, run_id: PositiveID, data: Save, db: Database) -> Plan:
    return service.save(db, product_id, run_id, data)


@router.post("/preview")
def preview(
    request: Request, product_id: PositiveID, run_id: PositiveID, data: Brief, db: Database
) -> Preview:
    settings = require_provider(request, db, planning=True)
    provider = settings.target(planning=True)
    item = service.prepare(db, product_id, run_id, data, provider)
    budget = writing.budget(db, settings, writing.timestamp())
    writing.check_budget(budget, item.estimate)
    return Preview(
        ticket=request.app.state.plan_confirmations.issue(item, settings),
        model=provider.model,
        provider=provider.public(),
        messages=item.messages,
        prompt_labels=[item.prompt_label],
        estimate_micro=item.estimate,
        max_tokens=item.max_tokens,
        budget=budget,
    )


@router.post("/confirm", response_model=Suggestion)
def confirm(
    request: Request, product_id: PositiveID, run_id: PositiveID, body: Confirmation, db: Database
):
    def authorize():
        settings = require_provider(request, db, planning=True)
        if not body.confirm_charge:
            raise HTTPException(403, "请先确认本次外发内容和费用。")
        item = request.app.state.plan_confirmations.consume(body.ticket, settings)
        if item.product_id != product_id or item.run_id != run_id:
            raise HTTPException(409, "确认与当前产品或稿件不符，请重新预览。")
        return item, settings

    def prepare() -> Work:
        item, original = authorize()
        # Validate before creating a job. Recheck under the dispatch lock after waiting.
        db.execute(text("BEGIN IMMEDIATE"))
        service.check_prompt(db, item)
        reload = request.app.state.reload_writing

        def run(session: Session, job_id: int) -> Outcome:
            settings = submission.current_settings(session, original, reload)
            result = service.generate(session, item, settings, job_id=job_id)
            return Outcome(
                "策划建议已生成，尚未采用。", JSONResponse(result.model_dump(mode="json"))
            )

        return Work(
            "plan",
            run,
            run_id=run_id,
            revision=item.brief.revision,
            local_model=original.target(planning=True).local,
        )

    if submission.background(request):
        return submission.submit(request, db, product_id, body, prepare)
    item, settings = authorize()
    return service.generate(db, item, settings)
