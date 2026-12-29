from fastapi import APIRouter

from app.db import Database
from app.writing.schemas import PositiveID

from . import service
from .schemas import EditProfile, Profile

router = APIRouter(prefix="/api/products/{product_id}/profile")


@router.get("")
def profile(product_id: PositiveID, db: Database) -> Profile:
    return service.current(db, product_id)


@router.put("")
def edit(product_id: PositiveID, body: EditProfile, db: Database) -> Profile:
    return service.save(db, product_id, body)
