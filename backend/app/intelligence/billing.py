"""Shared single-request accounting for selected topics and daily briefings."""

from typing import Literal

from sqlalchemy.orm import Session

from app.config import Settings
from app.providers import client
from app.system.preferences import check_billing
from app.writing import service as writing

from .models import IntelCharge


def dispatch(
    db: Session,
    settings: Settings,
    product_id: int,
    *,
    kind: Literal["intelligence", "briefing"],
    messages: list[dict[str, str]],
    estimate: int,
    max_tokens: int,
) -> tuple[client.Result, str]:
    """Caller consumed a purpose-specific ticket and rechecked inputs under the writer lock."""
    check_billing(db, settings)
    now = writing.timestamp()
    writing.check_budget(writing.budget(db, settings, now), estimate)
    provider = settings.target(planning=True)
    charge = IntelCharge(
        product_id=product_id,
        created_at=now,
        kind=kind,
        model=provider.record_name,
        cost_micro=estimate,
    )
    db.add(charge)
    db.commit()  # Reserve before I/O. A missing receipt keeps this reservation.

    result = client.complete(provider, messages, max_tokens=max_tokens)
    if result.usage:
        charge.input_tokens = result.usage.prompt_tokens
        charge.output_tokens = result.usage.completion_tokens
        charge.cost_micro = result.usage.cost(provider)
        db.commit()  # Billing survives invalid output and concurrent signal changes.
    note = "已按回执估算用量。" if result.usage else "无用量回执，保留预算预留。"
    if provider.local:
        note = "本机推理未计入云端费用。"
    return result, note
