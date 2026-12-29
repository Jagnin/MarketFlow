from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Database
from app.review.schemas import Expected
from app.writing.schemas import PositiveID

from . import service, xhs
from .schemas import ManualRecord, NewRecord, Overview, RecordVersion, UpdateMetrics

router = APIRouter(prefix="/api/products/{product_id}/publishing")


def saved(db: Session, product_id: int) -> Overview:
    db.flush()
    result = service.overview(db, product_id)
    db.commit()
    return result


@router.get("")
def overview(product_id: PositiveID, db: Database) -> Overview:
    db.execute(text("BEGIN"))
    return service.overview(db, product_id)


@router.post("/{run_id}/simulate", status_code=201)
def simulate(product_id: PositiveID, run_id: PositiveID, body: NewRecord, db: Database) -> Overview:
    service.record(db, product_id, run_id, body)
    return saved(db, product_id)


@router.post("/{run_id}/manual", status_code=201)
def manual(
    product_id: PositiveID, run_id: PositiveID, body: ManualRecord, db: Database
) -> Overview:
    service.record(db, product_id, run_id, body)
    return saved(db, product_id)


@router.post("/{run_id}/bundle")
def bundle(product_id: PositiveID, run_id: PositiveID, body: Expected, db: Database) -> Response:
    content = xhs.bundle(db, product_id, run_id, body)
    filename = f"marketflow-xhs-{run_id}-v{body.revision}.zip"
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/records/{record_id}/metrics")
def metrics(
    product_id: PositiveID, record_id: PositiveID, body: UpdateMetrics, db: Database
) -> Overview:
    service.save_metrics(db, product_id, record_id, body)
    return saved(db, product_id)


@router.post("/records/{record_id}/undo")
def undo(
    product_id: PositiveID, record_id: PositiveID, body: RecordVersion, db: Database
) -> Overview:
    service.undo(db, product_id, record_id, body)
    return saved(db, product_id)
