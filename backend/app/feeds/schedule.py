"""The workspace owns one polling loop. Do not replay missed intervals."""

from contextlib import contextmanager
from threading import Event, Thread
from typing import TYPE_CHECKING

from fastapi import HTTPException
from sqlalchemy import Engine

from app.events.store import Journal

from .collector import Collector

if TYPE_CHECKING:
    from app.jobs.workspace import WriteGate


def tick(collector: Collector, gate: WriteGate, journal: Journal, stop: Event) -> None:
    for product_id, feed_id, version in collector.due():
        if stop.is_set() or gate.enter(False):
            return
        try:
            collector.sync(product_id, feed_id, version, scheduled=True)
        except HTTPException as exc:
            # A concurrent manual action can remove, pause or edit a due feed.
            if exc.status_code not in (404, 409):
                journal.emit("intelligence", "feed_failed")
        except Exception:
            journal.emit("intelligence", "unexpected_error")
        finally:
            gate.leave()


@contextmanager
def running_feeds(engine: Engine, gate: WriteGate, journal: Journal):
    collector = Collector(engine)
    stop = Event()

    def poll():
        while not stop.is_set():
            try:
                tick(collector, gate, journal, stop)
            except Exception:
                journal.emit("intelligence", "unexpected_error")
            stop.wait(30)

    thread = Thread(target=poll, name="marketflow-feeds", daemon=True)
    thread.start()
    try:
        yield collector
    finally:
        stop.set()
        thread.join()
