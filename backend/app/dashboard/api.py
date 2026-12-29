from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from app.db import Database
from app.library.service import check_product
from app.writing.schemas import PositiveID
from app.writing.service import timestamp

from .channels import Channels, channels
from .operations import Operations, operations

router = APIRouter(prefix="/api/products/{product_id}/dashboard")


class Window(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: Literal["7", "30"] = "7"


class Dashboard(BaseModel):
    generated_at: str
    start: date
    end: date
    operations: Operations
    channels: Channels


@router.get("")
def dashboard(
    product_id: PositiveID, db: Database, window: Annotated[Window, Query()]
) -> Dashboard:
    # SQLite's legacy transaction mode does not start a transaction on SELECT.
    # All panels should reflect the same snapshot even if a job finishes mid-read.
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    now = timestamp()
    end = date.fromisoformat(now[:10])
    start = end - timedelta(days=int(window.days) - 1)
    return Dashboard(
        generated_at=now,
        start=start,
        end=end,
        operations=operations(db, product_id, start, end),
        channels=channels(db, product_id, start, end),
    )
