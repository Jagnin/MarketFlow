from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.jobs import state as jobs
from app.prompts.service import Active
from app.prompts.service import current as current_prompt
from app.providers import client
from app.providers.catalog import MAX_OUTPUT, Provider
from app.review.models import Revision
from app.review.read import get_run
from app.review.service import lock_current
from app.system.preferences import check_billing
from app.writing import service as writing

from . import prompt
from .models import PlanCharge, SavedPlan
from .schemas import Brief, Plan, Save, Suggestion


def require_xhs(current: Revision) -> None:
    if current.channel != "小红书":
        raise HTTPException(409, "图文策划仅适用于小红书稿件。")


def load(db: Session, product_id: int, run_id: int, revision: int | None) -> Plan | None:
    db.execute(text("BEGIN"))
    run = get_run(db, product_id, run_id)
    current = db.scalars(
        select(Revision).where(Revision.run_id == run.id).order_by(Revision.number.desc()).limit(1)
    ).one()
    if revision is not None and current.number != revision:
        raise HTTPException(409, "稿件已更新，请刷新后查看图文策划。")
    require_xhs(current)
    plan = db.get(SavedPlan, current.id)
    return Plan.model_validate(plan, from_attributes=True) if plan else None


def checked_plan(db: Session, current: Revision, version: int) -> SavedPlan | None:
    existing = db.get(SavedPlan, current.id)
    if (existing.version if existing else 0) != version:
        raise HTTPException(409, "策划草案已变化，请刷新并核对后再操作。")
    return existing


def save(db: Session, product_id: int, run_id: int, data: Save) -> Plan:
    _, current, _ = lock_current(db, product_id, run_id, data)
    require_xhs(current)
    row = checked_plan(db, current, data.version) or SavedPlan(revision_id=current.id)
    row.version = data.version + 1
    row.style = data.style
    row.shape = data.shape
    row.pages = [page.model_dump() for page in data.pages]
    row.brand = data.brand.model_dump() if data.brand else None
    db.add(row)
    db.commit()
    return Plan.model_validate(row, from_attributes=True)


def copy_plan(db: Session, old_revision: Revision, new_revision: Revision, version: int) -> Plan:
    """Carry an explicitly selected plan forward in the series adoption transaction."""
    require_xhs(new_revision)
    row = checked_plan(db, old_revision, version)
    if not row or old_revision.run_id != new_revision.run_id:
        raise HTTPException(409, "未找到当前稿件的策划草案，请刷新后核对。")
    copied = SavedPlan(
        revision_id=new_revision.id,
        version=1,
        style=row.style,
        shape=row.shape,
        pages=row.pages,
        brand=row.brand,
    )
    db.add(copied)
    return Plan.model_validate(copied, from_attributes=True)


@dataclass(frozen=True)
class Prepared:
    product_id: int
    run_id: int
    brief: Brief
    messages: list[dict[str, str]]
    max_tokens: int
    estimate: int
    preference: Active

    @property
    def prompt_label(self) -> str:
        version = f"v{self.preference.number}" if self.preference.number else "内置"
        return f"图文策划 · {version}"


def check_prompt(db: Session, item: Prepared) -> None:
    # The activation revision changes even if the original version is reselected.
    if current_prompt(db, item.product_id, "planning") != item.preference:
        raise HTTPException(409, "提示词已变化，请重新预览并确认。")


def prepare(
    db: Session, product_id: int, run_id: int, brief: Brief, provider: Provider
) -> Prepared:
    run, current, _ = lock_current(db, product_id, run_id, brief)
    require_xhs(current)
    preference = current_prompt(db, product_id, "planning")
    messages = prompt.messages(current, run.brief["topic"], brief, preference.content)
    max_tokens = max(MAX_OUTPUT, 256 + 512 * brief.count)
    estimate = provider.estimate(messages, max_tokens=max_tokens)
    return Prepared(product_id, run_id, brief, messages, max_tokens, estimate, preference)


def generate(
    db: Session, item: Prepared, settings: Settings, *, job_id: int | None = None
) -> Suggestion:
    # Serialize with writing reservations. Release the lock before waiting for the model.
    _, current, _ = lock_current(db, item.product_id, item.run_id, item.brief)
    require_xhs(current)
    check_prompt(db, item)
    check_billing(db, settings)
    now = writing.timestamp()
    writing.check_budget(writing.budget(db, settings, now), item.estimate)
    if job_id:
        jobs.dispatch_plan(db, job_id)
    provider = settings.target(planning=True)
    charge = PlanCharge(
        revision_id=current.id, created_at=now, model=provider.record_name, cost_micro=item.estimate
    )
    db.add(charge)
    db.commit()

    result = client.complete(provider, item.messages, max_tokens=item.max_tokens)
    if result.usage:
        charge.input_tokens = result.usage.prompt_tokens
        charge.output_tokens = result.usage.completion_tokens
        charge.cost_micro = result.usage.cost(provider)
        db.commit()
    note = "已按回执估算用量。" if result.usage else "无用量回执，保留预算预留。"
    if provider.local:
        note = "本机推理未计入云端费用。"
    pages = (
        prompt.parse(result.body, item.brief.count) if result.body and not result.error else None
    )
    if pages is None:
        reason = result.error or "模型返回的策划格式或张数不符。"
        raise HTTPException(502, f"{reason}{note}未自动重试。")

    # The user may have edited or reviewed this manuscript while waiting for the response.
    try:
        lock_current(db, item.product_id, item.run_id, item.brief)
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        raise HTTPException(409, f"稿件或审核状态已变化，未应用策划。{note}") from None
    return Suggestion(
        pages=pages.pages,
        model=charge.model,
        prompt_version=item.preference.number,
        cost_micro=charge.cost_micro,
        input_tokens=charge.input_tokens,
        output_tokens=charge.output_tokens,
    )
