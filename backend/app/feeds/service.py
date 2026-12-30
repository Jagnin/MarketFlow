"""Keep incoming publications separate from the human-curated market signals."""

from datetime import datetime, timedelta

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.intelligence.models import Signal
from app.intelligence.schemas import SignalRecord
from app.library.service import check_product
from app.writing.service import BEIJING

from .models import Article, Feed
from .schemas import Decision, Delete, Inbox, Item, State, Subscribe, Subscription, Update


def now() -> str:
    return datetime.now(BEIJING).replace(tzinfo=None, microsecond=0).isoformat()


def schedule(feed: Feed, stamp: str) -> None:
    feed.next_at = None
    if not feed.paused and feed.interval_hours:
        feed.next_at = (
            datetime.fromisoformat(stamp) + timedelta(hours=feed.interval_hours)
        ).isoformat()


def inbox(
    db: Session, product_id: int, feed_id: int | None, state: State, offset: int, active: set[int]
) -> Inbox:
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    feeds = []
    for feed in db.scalars(select(Feed).filter_by(product_id=product_id).order_by(Feed.id.desc())):
        info = Subscription.model_validate(feed, from_attributes=True)
        info.fetching = feed.id in active
        feeds.append(info)
    filters = [Article.product_id == product_id]
    if feed_id is not None:
        if not any(f.id == feed_id for f in feeds):
            raise HTTPException(404, "当前项目中找不到这个订阅源，请刷新。")
        filters.append(Article.feed_id == feed_id)
    counts = dict(pending=0, saved=0, dismissed=0)
    totals = select(Article.state, func.count()).where(*filters).group_by(Article.state)
    counts.update(db.execute(totals).all())
    query = (
        select(Article)
        .where(*filters, Article.state == state)
        .order_by(Article.id.desc())
        .offset(offset)
        .limit(20)
    )
    items = [Item.model_validate(row, from_attributes=True) for row in db.scalars(query)]
    return Inbox(feeds=feeds, items=items, total=counts[state], counts=counts)


def subscribe(db: Session, product_id: int, body: Subscribe) -> None:
    if not body.confirmed:
        raise HTTPException(403, "请先确认允许本机访问该公开订阅源。")
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    urls = set(db.scalars(select(Feed.url).where(Feed.product_id == product_id)))
    if body.url in urls:
        raise HTTPException(409, "本项目已订阅该地址，请查看已有订阅。")
    if len(urls) >= 20:
        raise HTTPException(409, "每个项目最多可添加 20 个订阅源。")
    feed = Feed(product_id=product_id, **body.model_dump(exclude={"confirmed"}))
    schedule(feed, now())
    db.add(feed)
    db.commit()


def require(db: Session, product_id: int, feed_id: int, version: int) -> Feed:
    feed = db.get(Feed, feed_id)
    if not feed or feed.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这个订阅源。")
    if feed.version != version:
        raise HTTPException(409, "订阅设置已在其他窗口更改，请刷新后再操作。")
    return feed


def change(db: Session, product_id: int, feed_id: int, body: Update | Delete) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    feed = require(db, product_id, feed_id, body.version)
    if isinstance(body, Delete):
        if not body.confirmed:
            raise HTTPException(403, "请先确认删除订阅及其收件箱记录。")
        db.delete(feed)
    else:
        timing = feed.interval_hours, feed.paused
        if (
            body.interval_hours
            and body.interval_hours != feed.interval_hours
            and not body.confirmed
        ):
            raise HTTPException(403, "请先确认允许按所选频率访问订阅源。")
        feed.name, feed.category = body.name, body.category
        feed.interval_hours, feed.paused = body.interval_hours, body.paused
        if timing != (feed.interval_hours, feed.paused):
            schedule(feed, now())
        feed.version += 1
    db.commit()


def _save_signal(db: Session, article: Article, feed: Feed) -> int:
    try:
        signal = SignalRecord(
            title=article.title,
            summary=article.summary,
            category=article.category,
            source=f"RSS · {feed.name} · {article.link or feed.url}",
            observed_on=article.collected_at[:10],
        )
    except ValidationError:
        raise HTTPException(422, "此条内容不符合情报规范，请核对后手动录入。") from None
    # Re-subscribing after deletion must not silently reactivate archived evidence.
    details = signal.model_dump(exclude={"observed_on", "category"})
    prior = db.scalar(select(Signal).filter_by(product_id=article.product_id, **details))
    if prior:
        if prior.archived:
            raise HTTPException(409, "相同情报已归档，请从情报库中恢复。")
        if prior.category != signal.category:
            raise HTTPException(409, f"情报库已有相同记录，请选择已有分类「{prior.category}」。")
        return prior.id
    row = Signal(product_id=article.product_id, **signal.model_dump())
    db.add(row)
    db.flush()
    return row.id


def decide(db: Session, product_id: int, item_id: int, body: Decision) -> None:
    db.execute(text("BEGIN IMMEDIATE"))
    item = db.get(Article, item_id)
    if not item or item.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这条采集记录。")
    if (item.state, body.state) not in {
        ("pending", "saved"),
        ("pending", "dismissed"),
        ("dismissed", "pending"),
    }:
        raise HTTPException(409, "该条记录已处理，请刷新收件箱。")
    if body.state == "saved":
        feed = db.get(Feed, item.feed_id)
        if not feed or feed.product_id != product_id:
            raise HTTPException(404, "当前项目中找不到此来源。")
        item.category = body.category
        item.signal_id = _save_signal(db, item, feed)
    item.state = body.state
    db.commit()
