from fastapi import APIRouter
from sqlalchemy import text

from app.db import Database
from app.writing.schemas import PositiveID

from . import plans, read, schemas, service
from .schemas import Desk

router = APIRouter(prefix="/api/products/{product_id}/campaigns")


@router.get("")
def desk(db: Database, product_id: PositiveID) -> Desk:
    db.execute(text("BEGIN"))
    return read.desk(db, product_id)


@router.post("", status_code=201)
def create(db: Database, product_id: PositiveID, body: schemas.Brief) -> Desk:
    return service.create(db, product_id, body)


@router.post("/{campaign_id}/edit")
def edit(db: Database, product_id: PositiveID, campaign_id: PositiveID, body: schemas.Edit) -> Desk:
    return service.change(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/state")
def change_state(
    db: Database, product_id: PositiveID, campaign_id: PositiveID, body: schemas.Change
) -> Desk:
    return service.change(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/archive")
def archive(
    db: Database, product_id: PositiveID, campaign_id: PositiveID, body: schemas.Archive
) -> Desk:
    return service.change(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/expenses")
def expense(
    db: Database, product_id: PositiveID, campaign_id: PositiveID, body: schemas.Charge
) -> Desk:
    return service.spend(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/expenses/{expense_id}/void")
def void(
    db: Database,
    product_id: PositiveID,
    campaign_id: PositiveID,
    expense_id: PositiveID,
    body: schemas.Confirm,
) -> Desk:
    return service.void(db, product_id, campaign_id, expense_id, body)


@router.post("/{campaign_id}/schedule")
def schedule(
    db: Database, product_id: PositiveID, campaign_id: PositiveID, body: schemas.Schedule
) -> Desk:
    return plans.schedule(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/link")
def link(
    db: Database,
    product_id: PositiveID,
    campaign_id: PositiveID,
    body: schemas.PlanChoice | schemas.RecordChoice,
) -> Desk:
    return plans.link(db, product_id, campaign_id, body)


@router.post("/{campaign_id}/unlink")
def unlink(
    db: Database,
    product_id: PositiveID,
    campaign_id: PositiveID,
    body: schemas.UnlinkPlan | schemas.UnlinkRecord,
) -> Desk:
    return plans.link(db, product_id, campaign_id, body, detach=True)
