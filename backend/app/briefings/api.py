from fastapi import APIRouter, Request
from sqlalchemy import text

from app.db import Database
from app.system.preferences import effective_settings
from app.writing.schemas import Confirmation, PositiveID, Preview

from . import generation, read, service
from .schemas import Adopt, Desk, Report, Selection

router = APIRouter(prefix="/api/products/{product_id}/intelligence/briefings")


@router.get("")
def desk(request: Request, db: Database, product_id: PositiveID, day: str | None = None) -> Desk:
    db.execute(text("BEGIN"))
    provider = effective_settings(request, db).target(planning=True)
    return read.desk(db, product_id, day, provider)


@router.post("/save")
def save(request: Request, db: Database, product_id: PositiveID, body: Selection) -> Report:
    with request.app.state.briefing_locks.reserve(product_id, body.day):
        return service.save(db, product_id, body)


@router.post("/preview")
def preview(request: Request, db: Database, product_id: PositiveID, body: Selection) -> Preview:
    return generation.preview(request, db, product_id, body)


@router.post("/confirm")
def confirm(request: Request, db: Database, product_id: PositiveID, body: Confirmation) -> Report:
    return generation.confirm(request, db, product_id, body)


@router.post("/adopt")
def adopt(db: Database, product_id: PositiveID, body: Adopt) -> Report:
    return service.adopt(db, product_id, body)
