"""Save yesterday's local summary on startup or Beijing day change, without model calls."""

from contextlib import contextmanager
from datetime import date, timedelta
from threading import Event, Thread
from typing import TYPE_CHECKING

from fastapi import HTTPException
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.events.store import Journal
from app.intelligence.models import Signal
from app.writing.service import timestamp

from . import analysis, read, service

if TYPE_CHECKING:
    from app.jobs.workspace import WriteGate


def _archive(db: Session, product_id: int, day: str):
    db.execute(text("BEGIN IMMEDIATE"))
    data = read.inputs(db, product_id, day)
    if not data.signals:
        return
    versions = read.history(db, product_id, day)
    if len(versions) >= service.LIMIT or any(
        v.model == "mock" and v.fingerprint == data.fingerprint for v in versions
    ):
        return
    report = read.report(data, analysis.local(data.focus, data.signals), "mock")
    report.automatic = True
    service.persist(db, product_id, report)


def archive_yesterday(
    engine: Engine,
    gate: WriteGate,
    locks: service.DayLocks,
    journal: Journal,
    stop: Event,
    today: str,
) -> bool:
    day = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    with Session(engine) as db:
        products = db.scalars(
            select(Signal.product_id).filter_by(observed_on=day, archived=False).distinct()
        ).all()
    complete = True
    for product_id in products:
        if stop.is_set() or gate.enter(False):
            return False
        try:
            with locks.reserve(product_id, day), Session(engine) as db:
                _archive(db, product_id, day)
        except HTTPException as exc:
            if exc.status_code != 409:
                journal.emit("intelligence", "briefing_failed")
            complete = False
        except Exception:
            journal.emit("intelligence", "briefing_failed")
            complete = False
        finally:
            gate.leave()
    return complete


@contextmanager
def running_rollover(engine: Engine, gate: WriteGate, locks: service.DayLocks, journal: Journal):
    stop = Event()

    def poll():
        finished = None
        while not stop.is_set():
            today = timestamp()[:10]
            if today != finished:
                try:
                    if archive_yesterday(engine, gate, locks, journal, stop, today):
                        finished = today
                except Exception:
                    journal.emit("intelligence", "briefing_failed")
            # A failed or blocked write is retried locally at a lower frequency.
            stop.wait(60 if today == finished else 900)

    thread = Thread(target=poll, name="marketflow-briefing", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
