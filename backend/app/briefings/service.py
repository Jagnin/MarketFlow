"""Persist immutable briefings. Only an explicit adoption can create a candidate idea."""

from contextlib import contextmanager
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.intelligence import service as editorial
from app.intelligence.models import Evidence, Idea
from app.intelligence.schemas import Brief, Proposal

from . import analysis, read
from .models import Adoption, Reference, Snapshot
from .schemas import Adopt, Report, Selection

LIMIT = 20


class DayLocks:
    """A single workspace can be open in multiple browser windows or app instances."""

    def __init__(self):
        self._guard = Lock()
        self._busy: set[tuple[int, str]] = set()

    @contextmanager
    def reserve(self, product_id: int, day: str):
        key = product_id, day
        with self._guard:
            if key in self._busy:
                raise HTTPException(409, "该项目当天的简报正在生成，请稍后刷新核对。")
            self._busy.add(key)
        try:
            yield
        finally:
            with self._guard:
                self._busy.remove(key)


def available(db: Session, data: read.Inputs, origin: str) -> Report | None:
    versions = read.history(db, data.product_id, data.day)
    for saved in versions:
        if saved.fingerprint == data.fingerprint and (saved.model == "mock") == (origin == "local"):
            if origin == "ai":
                raise HTTPException(409, "相同依据已有 AI 简报，请查看历史版本。")
            return saved
    if len(versions) >= LIMIT:
        raise HTTPException(409, "当日已保存 20 份简报，请查看历史版本。")
    return None


def persist(db: Session, product_id: int, report: Report) -> Report:
    row = Snapshot(
        product_id=product_id,
        day=report.day,
        created_at=report.created_at,
        fingerprint=report.fingerprint,
        origin="local" if report.model == "mock" else "ai",
        automatic=report.automatic,
        model=report.model,
        focus=report.focus.model_dump(),
        content=report.content.model_dump(),
    )
    db.add(row)
    db.flush()
    db.add_all(
        Reference(report_id=row.id, signal_id=s.id, position=position)
        for position, s in enumerate(report.signals)
    )
    report.id = row.id
    db.commit()
    return report


def save(db: Session, product_id: int, body: Selection) -> Report:
    db.execute(text("BEGIN IMMEDIATE"))
    data = read.match(db, product_id, body)
    existing = available(db, data, "local")
    if existing:
        return existing
    content = analysis.local(data.focus, data.signals)
    return persist(db, product_id, read.report(data, content, "mock"))


def _existing(db: Session, product_id: int, brief: Brief, idea: Proposal) -> int | None:
    # A later edition of the same briefing can still recommend an earlier idea.
    ids = db.scalars(
        select(Idea.id).filter_by(
            product_id=product_id,
            channel=brief.channel,
            audience=brief.audience,
            kind=brief.kind,
            topic=idea.topic,
        )
    )
    for idea_id in ids:
        links = db.scalars(
            select(Evidence.signal_id).filter_by(idea_id=idea_id).order_by(Evidence.position)
        )
        if list(links) == idea.signal_ids:
            return idea_id
    return None


def adopt(db: Session, product_id: int, body: Adopt) -> Report:
    db.execute(text("BEGIN IMMEDIATE"))
    row = db.get(Snapshot, body.report_id)
    if not row or row.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这份简报。")
    report = next(v for v in read.history(db, product_id, row.day) if v.id == body.report_id)
    if body.index >= len(report.content.ideas):
        raise HTTPException(404, "找不到这条推荐。")
    if report.idea_ids[body.index] is not None:
        return report
    item = report.content.ideas[body.index]
    if not set(item.signal_ids) <= {s.id for s in report.signals if not s.archived}:
        raise HTTPException(409, "推荐所引用的情报已归档或不可用，请先核对依据。")
    brief = Brief(
        audience=report.focus.audience,
        channel=report.focus.channel,
        kind=report.focus.kind,
        signal_ids=item.signal_ids,
    )
    proposal = Proposal(**item.model_dump(exclude={"priority"}))
    idea_id = _existing(db, product_id, brief, proposal)
    if idea_id is None:
        idea_id = editorial.store(db, product_id, brief, [proposal], report.model)[0]
    db.add(Adoption(report_id=row.id, position=body.index, idea_id=idea_id))
    db.commit()
    report.idea_ids[body.index] = idea_id
    return report
