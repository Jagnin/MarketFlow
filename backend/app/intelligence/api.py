"""No fetching, publishing or model dispatch on observation intake."""

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.db import Database
from app.system.preferences import effective_settings
from app.writing.schemas import Confirmation, PositiveID, Preview

from . import generation, service
from .schemas import Archive, Brief, Decision, Observation, Overview, Schedule

router = APIRouter(prefix="/api/products/{product_id}/intelligence")


@router.get("")
def overview(request: Request, product_id: PositiveID, db: Database) -> Overview:
    db.execute(text("BEGIN"))
    provider = effective_settings(request, db).target(planning=True)
    return service.overview(db, product_id, provider)


@router.post("/signals", status_code=201)
def observe(request: Request, product_id: PositiveID, body: Observation, db: Database) -> Overview:
    service.record(db, product_id, body)
    return overview(request, product_id, db)


@router.post("/signals/{signal_id}/archive")
def archive(
    request: Request, product_id: PositiveID, signal_id: PositiveID, body: Archive, db: Database
) -> Overview:
    service.archive(db, product_id, signal_id, body.archived)
    return overview(request, product_id, db)


@router.post("/template", status_code=201)
def template(request: Request, product_id: PositiveID, body: Brief, db: Database) -> Overview:
    generation.template(db, product_id, body)
    return overview(request, product_id, db)


@router.post("/preview")
def preview(request: Request, product_id: PositiveID, body: Brief, db: Database) -> Preview:
    return generation.preview(request, db, product_id, body)


@router.post("/confirm")
def confirm(request: Request, product_id: PositiveID, body: Confirmation, db: Database) -> Overview:
    generation.confirm(request, db, product_id, body)
    return overview(request, product_id, db)


@router.post("/ideas/{idea_id}/state")
def state(
    request: Request, product_id: PositiveID, idea_id: PositiveID, body: Decision, db: Database
) -> Overview:
    service.decide(db, product_id, idea_id, body)
    return overview(request, product_id, db)


@router.post("/ideas/{idea_id}/schedule")
def schedule(
    request: Request, product_id: PositiveID, idea_id: PositiveID, body: Schedule, db: Database
) -> Overview:
    service.decide(db, product_id, idea_id, body)
    return overview(request, product_id, db)
