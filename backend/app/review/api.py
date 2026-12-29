from fastapi import APIRouter
from sqlalchemy import text

from app.db import Database
from app.library.service import check_product
from app.writing.schemas import PositiveID

from . import read, service
from .schemas import Board, Decision, Edit, Expected, Export, Manuscript

router = APIRouter(prefix="/api/products/{product_id}/review")


@router.get("")
def board(product_id: PositiveID, db: Database) -> Board:
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    return read.board(db, product_id)


@router.get("/{run_id}")
def detail(product_id: PositiveID, run_id: PositiveID, db: Database) -> Manuscript:
    db.execute(text("BEGIN"))
    return read.manuscript(db, product_id, read.get_run(db, product_id, run_id))


@router.post("/{run_id}/edit")
def edit(product_id: PositiveID, run_id: PositiveID, data: Edit, db: Database) -> Manuscript:
    run = service.edit(db, product_id, run_id, data)
    result = read.manuscript(db, product_id, run)
    db.commit()
    return result


@router.post("/{run_id}/decision")
def decide(product_id: PositiveID, run_id: PositiveID, data: Decision, db: Database) -> Manuscript:
    run = service.decide(db, product_id, run_id, data)
    result = read.manuscript(db, product_id, run)
    db.commit()
    return result


@router.post("/{run_id}/export")
def export(product_id: PositiveID, run_id: PositiveID, data: Expected, db: Database) -> Export:
    return service.export(db, product_id, run_id, data)
