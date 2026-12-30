"""One in-flight request per subscription. Never hold a SQLite lock over the network."""

import hashlib
from contextlib import contextmanager
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import Engine, select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from . import service, transport
from .models import Article, Feed
from .parser import Entry, parse


def _identity(entry: Entry) -> str:
    if entry.uid:
        return "id:" + entry.uid
    if entry.link:
        return "link:" + entry.link
    content = "\n".join((entry.title, entry.summary, entry.published_on or ""))
    return "text:" + hashlib.sha256(content.encode()).hexdigest()


def _store(db: Session, feed: Feed, entries: list[Entry], stamp: str) -> None:
    # Reject duplicates by either article URL in this project or ID in this feed.
    # Remember ignored and saved entries too, including repeats within one response.
    statement = insert(Article).on_conflict_do_nothing().returning(Article.id)
    for entry in reversed(entries):
        new_id = db.scalar(
            statement.values(
                product_id=feed.product_id,
                feed_id=feed.id,
                identity=_identity(entry),
                title=entry.title,
                summary=entry.summary,
                link=entry.link,
                published_on=entry.published_on,
                collected_at=stamp,
                category=feed.category,
                state="pending",
            )
        )
        if new_id is None:
            feed.skipped += 1
        else:
            feed.added += 1


class Collector:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._active: set[int] = set()
        self._lock = Lock()

    def active(self) -> set[int]:
        with self._lock:
            return self._active.copy()

    @contextmanager
    def reserve(self, feed_id: int):
        with self._lock:
            if feed_id in self._active:
                raise HTTPException(409, "该订阅正在处理，请稍后刷新。")
            self._active.add(feed_id)
        try:
            yield
        finally:
            with self._lock:
                self._active.remove(feed_id)

    def due(self):
        query = (
            select(Feed.product_id, Feed.id, Feed.version)
            .where(Feed.next_at <= service.now(), Feed.paused.is_(False), Feed.interval_hours > 0)
            .order_by(Feed.next_at, Feed.id)
            .limit(5)
        )
        with Session(self.engine) as db:
            return db.execute(query).all()

    def sync(self, product_id: int, feed_id: int, version: int, *, scheduled: bool = False):
        with self.reserve(feed_id):
            with Session(self.engine) as db:
                feed = service.require(db, product_id, feed_id, version)
                if feed.paused:
                    raise HTTPException(409, "订阅已暂停，请先恢复。")
                if scheduled and (
                    not feed.interval_hours or not feed.next_at or feed.next_at > service.now()
                ):
                    return
                url, etag, modified = feed.url, feed.etag, feed.modified
                if scheduled:
                    # Reserve the next window before doing I/O. A crash or a failed
                    # commit must not turn the 30-second poll into repeated requests.
                    service.schedule(feed, service.now())
                    db.commit()

            problem = None
            try:
                response = transport.fetch(url, etag, modified)
                entries = parse(response.body, url) if response.body is not None else []
            except transport.FeedError as exc:
                problem = str(exc)
            except Exception:
                # Never disclose raw server responses, transport exceptions or URLs.
                problem = "无法完成本次采集，请核对订阅源或稍后再试。"

            with Session(self.engine) as db:
                db.execute(text("BEGIN IMMEDIATE"))
                feed = service.require(db, product_id, feed_id, version)
                stamp = service.now()
                feed.last_checked_at = stamp
                feed.last_error = problem
                feed.added = feed.skipped = 0
                service.schedule(feed, stamp)
                if problem is None:
                    _store(db, feed, entries, stamp)
                    feed.last_success_at = stamp
                    feed.etag, feed.modified = response.etag, response.modified
                db.commit()
            if problem is not None:
                raise HTTPException(502, problem)
