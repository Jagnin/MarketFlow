from fastapi import APIRouter
from sqlalchemy import text

from app.db import Database
from app.library.service import check_product
from app.writing.schemas import PositiveID

from . import read, service
from .schemas import Cancel, Change, Create, Overview

router = APIRouter(prefix="/api/products/{product_id}/calendar")


@router.get("")
def overview(product_id: PositiveID, db: Database) -> Overview:
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    return read.overview(db, product_id)


@router.post("", status_code=201)
def create(product_id: PositiveID, body: Create, db: Database) -> Overview:
    return service.schedule(db, product_id, body)


@router.put("/{plan_id}")
def change(product_id: PositiveID, plan_id: PositiveID, body: Change, db: Database) -> Overview:
    return service.schedule(db, product_id, body, plan_id)


@router.post("/{plan_id}/cancel")
def cancel(product_id: PositiveID, plan_id: PositiveID, body: Cancel, db: Database) -> Overview:
    return service.cancel(db, product_id, plan_id, body)
