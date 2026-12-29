"""A local query surface and an explicit, bounded, offline JSON export."""

import platform
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from time import time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app import __version__
from app.config import DATABASE_NAME

from .catalog import CATALOG, Level, Source
from .store import Event, Identifier, Journal

router = APIRouter(prefix="/api/settings/logs")
REPORT_LIMIT = 100


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Level | None = None
    source: Source | None = None
    days: int = 7
    q: str = Field(default="", max_length=80)

    @field_validator("days")
    @classmethod
    def window(cls, value: int):
        if value not in (1, 7, 30):
            raise ValueError("Unsupported time range")
        return value


class Search(Filters):
    cursor: Identifier | None = None
    limit: int = Field(default=25, ge=1, le=100)


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    filters: Filters = Field(default_factory=Filters)


def matching(journal: Journal, filters: Filters) -> tuple[list[Event], str, dict]:
    rows, storage = journal.recent()
    threshold = int(time()) - filters.days * 86400
    query = filters.q.strip().casefold()
    matches: list[Event] = []
    counts = Counter()
    for event in rows:
        # A writing task belongs to both the writing module and the jobs view.
        related_job = filters.source == "jobs" and event.job_id is not None
        if filters.source and filters.source != event.source and not related_job:
            continue
        if event.timestamp < threshold:
            continue
        detail = CATALOG[event.code]
        if filters.level and filters.level != detail.level:
            continue
        if query:
            number = f"#{event.job_id}" if event.job_id else ""
            terms = (event.code, event.trace_id or "", number, detail.message, detail.hint)
            if query.startswith("#") and query != number:
                continue
            if not any(query in part.casefold() for part in terms):
                continue
        matches.append(event)
        counts[detail.level] += 1
    return matches, storage, {level: counts[level] for level in ("info", "warning", "error")}


@router.get("")
def recent(request: Request, filters: Annotated[Search, Query()]):
    matches, storage, counts = matching(request.app.state.journal, filters)
    start = 0
    if filters.cursor:
        # A cursor remains stable as new entries arrive at the front.
        start = next((i + 1 for i, row in enumerate(matches) if row.id == filters.cursor), 0)
        if not start:
            raise HTTPException(409, "这页日志已过期，请刷新列表。")
    page = matches[start : start + filters.limit]
    return {
        "items": [row.public() for row in page],
        "next_cursor": page[-1].id if start + len(page) < len(matches) else None,
        "total": len(matches),
        "counts": counts,
        "storage": storage,
    }


def database_health(directory: Path, expected: str) -> str:
    # Do not block an export when the main database is precisely what failed.
    try:
        uri = (directory / DATABASE_NAME).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            versions = db.execute("SELECT version_num FROM alembic_version LIMIT 2").fetchall()
            if versions != [(expected,)]:
                return "version_mismatch"
            db.execute("SELECT 1 FROM products LIMIT 1").fetchone()
            return "ok"
    except sqlite3.Error, OSError, ValueError:
        return "unavailable"


@router.post("/report")
def report(request: Request, data: Export):
    if not data.confirmed:
        raise HTTPException(403, "请先确认诊断报告范围。")
    state = request.app.state
    matches, storage, counts = matching(state.journal, data.filters)
    created = datetime.now(UTC)
    name = f"marketflow-diagnostics-{created:%Y%m%dT%H%M%SZ}.json"
    # Build from public fields. In particular, never serialize the incoming query,
    # settings object, OS environment, filename, database content or raw exception.
    payload = {
        "format_version": 1,
        "created_at": created.isoformat(),
        "app_version": __version__,
        "python_version": platform.python_version(),
        "sqlite_version": sqlite3.sqlite_version,
        "schema_version": state.schema_version,
        "database_health": database_health(state.settings.data_dir, state.schema_version),
        "storage": storage,
        "counts": counts,
        "total": len(matches),
        "truncated": len(matches) > REPORT_LIMIT,
        "events": [row.public() for row in matches[:REPORT_LIMIT]],
    }
    return JSONResponse(payload, headers={"Content-Disposition": f'attachment; filename="{name}"'})
