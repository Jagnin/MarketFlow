from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Database
from app.writing.schemas import PositiveID

from . import service
from .schemas import CreateAccount, EditAccount, Overview, SaveEntry

router = APIRouter(prefix="/api/products/{product_id}/accounts")


def saved(db: Session, product_id: int) -> Overview:
    db.flush()
    result = service.overview(db, product_id)
    db.commit()
    return result


@router.get("")
def overview(product_id: PositiveID, db: Database) -> Overview:
    return service.overview(db, product_id)


@router.post("", status_code=201)
def create(product_id: PositiveID, body: CreateAccount, db: Database) -> Overview:
    db.execute(text("BEGIN IMMEDIATE"))
    service.create(db, product_id, body)
    return saved(db, product_id)


@router.post("/{account_id}/edit")
def edit(
    product_id: PositiveID, account_id: PositiveID, body: EditAccount, db: Database
) -> Overview:
    db.execute(text("BEGIN IMMEDIATE"))
    service.edit(db, product_id, account_id, body)
    return saved(db, product_id)


@router.post("/{account_id}/entries")
def save_entry(
    product_id: PositiveID, account_id: PositiveID, body: SaveEntry, db: Database
) -> Overview:
    db.execute(text("BEGIN IMMEDIATE"))
    service.save_entry(db, product_id, account_id, body)
    return saved(db, product_id)
