"""Explicit, single-use consent and durable accounting for one topic request."""

from dataclasses import dataclass

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.projects.service import current
from app.providers import client
from app.providers.catalog import MAX_OUTPUT
from app.system.preferences import check_billing
from app.writing import service as writing
from app.writing.api import require_provider
from app.writing.schemas import Confirmation, Preview

from . import prompt, service
from .models import IntelCharge
from .schemas import Brief


@dataclass(frozen=True)
class Prepared:
    product_id: int
    brief: Brief
    messages: list[dict[str, str]]
    estimate: int


def template(db: Session, product_id: int, body: Brief) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    signals = service.selected(db, product_id, body)
    service.store(db, product_id, body, prompt.template(body, signals), "mock")
    db.commit()


def _messages(db: Session, product_id: int, body: Brief) -> list[dict[str, str]]:
    project = current(db, product_id)
    return prompt.messages(project.name, body, service.selected(db, product_id, body))


def preview(request: Request, db: Session, product_id: int, body: Brief) -> Preview:
    db.execute(text("BEGIN"))
    settings = require_provider(request, db, planning=True)
    provider = settings.target(planning=True)
    messages = _messages(db, product_id, body)
    if prompt.sensitive(messages[1]["content"], provider.key):
        raise HTTPException(422, "选题输入疑似含有凭据，请先核对并移除。")
    estimate = provider.estimate(messages, max_tokens=MAX_OUTPUT)
    budget = writing.budget(db, settings, writing.timestamp())
    writing.check_budget(budget, estimate)
    item = Prepared(product_id, body, messages, estimate)
    return Preview(
        ticket=request.app.state.intelligence_confirmations.issue(item, settings),
        model=provider.model,
        provider=provider.public(),
        messages=messages,
        prompt_labels=["市场情报选题 · 内置"],
        estimate_micro=estimate,
        max_tokens=MAX_OUTPUT,
        budget=budget,
    )


def _recheck(db: Session, item: Prepared, note: str = "") -> None:
    try:
        if item.messages == _messages(db, item.product_id, item.brief):
            return
    except HTTPException as error:
        if error.status_code not in (404, 409, 422):
            raise
    raise HTTPException(409, f"项目或情报已变化，未保存选题。请刷新后核对。{note}")


def confirm(request: Request, db: Session, product_id: int, body: Confirmation) -> None:
    if not body.confirm_charge:
        raise HTTPException(403, "请先核对并确认本次选题的发送内容与费用。")
    db.execute(text("BEGIN IMMEDIATE"))
    settings = require_provider(request, db, planning=True)
    item = request.app.state.intelligence_confirmations.consume(body.ticket, settings)
    if item.product_id != product_id:
        raise HTTPException(409, "确认与当前项目不符，请重新预览。")
    _recheck(db, item)
    check_billing(db, settings)
    now = writing.timestamp()
    writing.check_budget(writing.budget(db, settings, now), item.estimate)
    provider = settings.target(planning=True)
    charge = IntelCharge(
        product_id=product_id, created_at=now, model=provider.record_name, cost_micro=item.estimate
    )
    db.add(charge)
    db.commit()  # Reserve before I/O. A missing receipt keeps this reservation.

    result = client.complete(provider, item.messages, max_tokens=MAX_OUTPUT)
    if result.usage:
        charge.input_tokens = result.usage.prompt_tokens
        charge.output_tokens = result.usage.completion_tokens
        charge.cost_micro = result.usage.cost(provider)
        db.commit()  # Billing survives invalid output and concurrent signal changes.
    note = "已按回执估算用量。" if result.usage else "无用量回执，保留预算预留。"
    if provider.local:
        note = "本机推理未计入云端费用。"
    ideas = (
        prompt.parse(result.body, item.brief.signal_ids, provider.key)
        if result.body and not result.error
        else None
    )
    if ideas is None:
        reason = result.error or "模型未返回三个不同的有效选题，或引用了未选中的情报。"
        raise HTTPException(502, f"{reason}{note}未自动重试。")

    db.expire_all()
    db.execute(text("BEGIN IMMEDIATE"))
    _recheck(db, item, note)
    service.store(db, product_id, item.brief, ideas, provider.record_name)
    db.commit()
