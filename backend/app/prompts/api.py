from fastapi import APIRouter

from app.db import Database
from app.writing.schemas import PositiveID

from . import service
from .schemas import Save, Slot, Switch

router = APIRouter(prefix="/api/products/{product_id}/prompts")


@router.get("")
def overview(product_id: PositiveID, db: Database) -> list[Slot]:
    return service.overview(db, product_id)


@router.post("", status_code=201)
def save(product_id: PositiveID, body: Save, db: Database) -> Slot:
    return service.update(db, product_id, body)


@router.put("")
def activate(product_id: PositiveID, body: Switch, db: Database) -> Slot:
    return service.update(db, product_id, body)
