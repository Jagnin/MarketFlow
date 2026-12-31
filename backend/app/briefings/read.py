"""Live, scoped totals and the evidence-backed versions saved for one Beijing day."""

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import get_args

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.feeds.models import Article
from app.intelligence.models import Idea, Signal
from app.intelligence.schemas import Category, SignalInfo
from app.projects.service import current
from app.providers.catalog import Provider
from app.writing.service import timestamp

from . import analysis
from .models import Adoption, Reference, Snapshot
from .schemas import Content, Desk, Focus, Report, Selection


@dataclass(frozen=True)
class Inputs:
    product_id: int
    day: str
    focus: Focus
    signals: list[Signal]
    counts: dict[str, int]
    fingerprint: str


def check_day(day: str, today: str) -> None:
    try:
        parsed = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(422, "请填写有效的简报日期。") from None
    if parsed.isoformat() != day or not "2000-01-01" <= day <= today:
        raise HTTPException(422, "简报日期应为 2000 年至今天的日期（北京时间）。")


def inputs(db: Session, product_id: int, day: str) -> Inputs:
    check_day(day, timestamp()[:10])
    profile = current(db, product_id)
    channel = profile.channels[0] if profile.channels else "通用"
    focus = Focus(
        name=profile.name,
        scene=profile.scene,
        goal=profile.goal,
        audience=profile.audience or "目标读者",
        channel=channel,
        kind="短文" if channel == "微信公众号" else "短帖",
    )
    rows = db.scalars(
        select(Signal).filter_by(product_id=product_id, observed_on=day, archived=False)
    ).all()
    counts = Counter(row.category for row in rows)
    signals = analysis.select_signals(focus, rows)
    # Signal records are immutable. Duplicate suppression and consent follow the
    # actual inputs, not unrelated RSS arrivals or the time of a page refresh.
    signature = ["brief-v1", product_id, day, focus.model_dump(), [s.id for s in signals]]
    fingerprint = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    return Inputs(
        product_id,
        day,
        focus,
        signals,
        {category: counts[category] for category in get_args(Category)},
        fingerprint,
    )


def match(db: Session, product_id: int, body: Selection, note: str = "") -> Inputs:
    data = inputs(db, product_id, body.day)
    if not data.signals or data.fingerprint != body.fingerprint:
        raise HTTPException(409, f"简报依据或项目定位已变化，请刷新并重新核对。{note}")
    return data


def report(data: Inputs, content: Content, model: str) -> Report:
    return Report(
        id=None,
        day=data.day,
        created_at=timestamp(),
        model=model,
        fingerprint=data.fingerprint,
        focus=data.focus,
        signals=[SignalInfo.model_validate(s, from_attributes=True) for s in data.signals],
        content=content,
        idea_ids=[None] * len(content.ideas),
    )


def history(db: Session, product_id: int, day: str) -> list[Report]:
    saved = db.scalars(
        select(Snapshot).filter_by(product_id=product_id, day=day).order_by(Snapshot.id.desc())
    ).all()
    if not saved:
        return []
    ids = [s.id for s in saved]
    sources = defaultdict(list)
    for rid, signal in db.execute(
        select(Reference.report_id, Signal)
        .join(Signal)
        .where(
            Reference.report_id.in_(ids), Signal.product_id == product_id, Signal.observed_on == day
        )
        .order_by(Reference.position)
    ):
        sources[rid].append(SignalInfo.model_validate(signal, from_attributes=True))
    adopted = {
        (rid, pos): idea_id
        for rid, pos, idea_id in db.execute(
            select(Adoption.report_id, Adoption.position, Adoption.idea_id)
            .join(Idea)
            .where(Adoption.report_id.in_(ids), Idea.product_id == product_id)
        )
    }
    return [
        Report(
            id=row.id,
            automatic=row.automatic,
            day=day,
            created_at=row.created_at,
            model=row.model,
            fingerprint=row.fingerprint,
            focus=row.focus,
            content=row.content,
            signals=sources[row.id],
            idea_ids=[adopted.get((row.id, n)) for n in range(len(row.content["ideas"]))],
        )
        for row in saved
    ]


def desk(db: Session, product_id: int, day: str | None, provider: Provider) -> Desk:
    today = timestamp()[:10]
    day = today if day is None else day
    data = inputs(db, product_id, day)
    tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    collected, pending = db.execute(
        select(func.count(), func.count().filter(Article.state == "pending")).where(
            Article.product_id == product_id,
            Article.collected_at >= day,
            Article.collected_at < tomorrow,
        )
    ).one()
    versions = history(db, product_id, day)
    local = next(
        (r for r in versions if r.model == "mock" and r.fingerprint == data.fingerprint), None
    )
    if data.signals and local is None:
        local = report(data, analysis.local(data.focus, data.signals), "mock")
    return Desk(
        day=day,
        today=today,
        collected=collected,
        pending=pending,
        counts=data.counts,
        local=local,
        history=versions,
        provider=provider.public() if provider.enabled else None,
    )
