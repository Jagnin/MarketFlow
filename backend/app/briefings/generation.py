"""Consent to one selected day and its exact approved inputs, never a recurring model call."""

from dataclasses import dataclass

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.intelligence.billing import dispatch
from app.intelligence.prompt import sensitive
from app.writing import service as writing
from app.writing.api import require_provider
from app.writing.schemas import Confirmation, Preview

from . import prompt, read, service
from .schemas import Report, Selection

MAX_TOKENS = 2000


@dataclass(frozen=True)
class Prepared:
    product_id: int
    selection: Selection
    messages: list[dict[str, str]]
    estimate: int


def preview(request: Request, db: Session, product_id: int, body: Selection) -> Preview:
    db.execute(text("BEGIN"))
    settings = require_provider(request, db, planning=True)
    provider = settings.target(planning=True)
    data = read.match(db, product_id, body)
    service.available(db, data, "ai")
    messages = prompt.messages(data.day, data.focus, data.signals)
    if sensitive(messages[1]["content"], provider.key):
        raise HTTPException(422, "简报输入疑似含有凭据，请先核对并移除。")
    estimate = provider.estimate(messages, max_tokens=MAX_TOKENS)
    budget = writing.budget(db, settings, writing.timestamp())
    writing.check_budget(budget, estimate)
    item = Prepared(product_id, body, messages, estimate)
    return Preview(
        ticket=request.app.state.briefing_confirmations.issue(item, settings),
        model=provider.model,
        provider=provider.public(),
        messages=messages,
        prompt_labels=["每日营销简报 · 内置"],
        estimate_micro=estimate,
        max_tokens=MAX_TOKENS,
        budget=budget,
    )


def _recheck(db: Session, item: Prepared, note: str = "") -> read.Inputs:
    data = read.match(db, item.product_id, item.selection, note)
    if prompt.messages(data.day, data.focus, data.signals) != item.messages:
        raise HTTPException(409, f"简报发送内容已变，请重新核对。{note}")
    service.available(db, data, "ai")
    return data


def confirm(request: Request, db: Session, product_id: int, body: Confirmation) -> Report:
    if not body.confirm_charge:
        raise HTTPException(403, "请先核对并确认本次简报的发送内容与费用。")
    db.execute(text("BEGIN IMMEDIATE"))
    settings = require_provider(request, db, planning=True)
    item = request.app.state.briefing_confirmations.consume(body.ticket, settings)
    if item.product_id != product_id:
        raise HTTPException(409, "确认与当前项目不符，请重新预览。")
    with request.app.state.briefing_locks.reserve(product_id, item.selection.day):
        data = _recheck(db, item)
        allowed = [s.id for s in data.signals]
        provider = settings.target(planning=True)
        result, note = dispatch(
            db,
            settings,
            product_id,
            kind="briefing",
            messages=item.messages,
            estimate=item.estimate,
            max_tokens=MAX_TOKENS,
        )
        content = (
            prompt.parse(result.body, allowed, provider.key)
            if result.body and not result.error
            else None
        )
        if content is None:
            reason = result.error or "简报格式或情报引用无效，未保存分析结果。"
            raise HTTPException(502, f"{reason}{note}未自动重试。")
        db.expire_all()
        db.execute(text("BEGIN IMMEDIATE"))
        final = _recheck(db, item, note)
        report = read.report(final, content, provider.record_name)
        return service.persist(db, product_id, report)
