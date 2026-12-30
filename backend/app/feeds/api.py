from fastapi import APIRouter, Query, Request

from app.db import Database
from app.writing.schemas import PositiveID

from . import service
from .schemas import Decision, Delete, Inbox, Revision, State, Subscribe, Update

router = APIRouter(prefix="/api/products/{product_id}/intelligence/feeds")


@router.get("")
def inbox(
    request: Request,
    product_id: PositiveID,
    db: Database,
    state: State = "pending",
    feed_id: PositiveID | None = None,
    offset: int = Query(0, ge=0, le=10_000_000),
) -> Inbox:
    return service.inbox(db, product_id, feed_id, state, offset, request.app.state.feeds.active())


@router.post("", status_code=201)
def subscribe(product_id: PositiveID, body: Subscribe, db: Database):
    service.subscribe(db, product_id, body)
    return {"ok": True}


@router.post("/{feed_id}/settings")
def change(
    request: Request, product_id: PositiveID, feed_id: PositiveID, body: Update, db: Database
):
    with request.app.state.feeds.reserve(feed_id):
        service.change(db, product_id, feed_id, body)
    return {"ok": True}


@router.post("/{feed_id}/delete")
def remove(
    request: Request, product_id: PositiveID, feed_id: PositiveID, body: Delete, db: Database
):
    with request.app.state.feeds.reserve(feed_id):
        service.change(db, product_id, feed_id, body)
    return {"ok": True}


@router.post("/{feed_id}/sync")
def sync(request: Request, product_id: PositiveID, feed_id: PositiveID, body: Revision):
    request.app.state.feeds.sync(product_id, feed_id, body.version)
    return {"ok": True}


@router.post("/items/{item_id}/state")
def decide(product_id: PositiveID, item_id: PositiveID, body: Decision, db: Database):
    service.decide(db, product_id, item_id, body)
    return {"ok": True}
