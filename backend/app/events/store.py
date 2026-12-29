"""Workspace-scoped, bounded journal independent of the business database."""

import sqlite3
import stat
from collections import deque
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex
from threading import Lock
from time import time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .catalog import CATALOG, Source

MAX_EVENTS = 1000
MAX_AGE = 30 * 86400
Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: Identifier
    timestamp: int = Field(ge=0, le=253402300799)
    source: Source
    code: str
    trace_id: Identifier | None
    job_id: int | None = Field(gt=0, le=2**63 - 1)
    status: int | None = Field(ge=100, le=599)
    elapsed_ms: int | None = Field(ge=0, le=2**63 - 1)

    @field_validator("code")
    @classmethod
    def known_code(cls, code: str) -> str:
        if code not in CATALOG:
            raise ValueError("Unknown diagnostic event")
        return code

    def public(self) -> dict:
        description = CATALOG[self.code]
        return self.model_dump(exclude={"timestamp"}) | {
            "at": datetime.fromtimestamp(self.timestamp, UTC).isoformat(),
            "level": description.level,
            "message": description.message,
            "hint": description.hint,
        }


def _check_path(path: Path, *, directory: bool = False) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    redirected = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    regular = stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if redirected or not (stat.S_ISDIR(info.st_mode) if directory else regular):
        raise OSError("Invalid journal location")


class Journal:
    def __init__(self, folder: Path):
        self._lock = Lock()
        self._rows: deque[Event] = deque(maxlen=MAX_EVENTS)
        self._db: sqlite3.Connection | None = None
        try:
            self._open(folder / "logs")
        except sqlite3.Error, OSError, ValidationError, UnicodeError:
            self._fallback()

    def _open(self, folder: Path) -> None:
        _check_path(folder, directory=True)
        folder.mkdir(mode=0o700, exist_ok=True)
        file = folder / "events.sqlite3"
        for suffix in ("", "-journal", "-shm", "-wal"):
            _check_path(folder / (file.name + suffix))
        db = sqlite3.connect(file, timeout=0.15, check_same_thread=False)
        self._db = db
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA secure_delete=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16384)
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS events(
                id TEXT PRIMARY KEY, timestamp INTEGER NOT NULL, source TEXT NOT NULL,
                code TEXT NOT NULL, trace_id TEXT, job_id INTEGER, status INTEGER, elapsed_ms INTEGER
            )""")
            self._prune(db, int(time()))
            recent = db.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT ?", (MAX_EVENTS,))
            # Validate disk metadata too. Never trust even a locally edited log file.
            self._rows.extendleft(Event.model_validate(dict(row)) for row in recent)

    @staticmethod
    def _prune(db: sqlite3.Connection, now: int) -> None:
        db.execute("DELETE FROM events WHERE timestamp < ? OR timestamp > ?", (now - MAX_AGE, now))
        db.execute(
            "DELETE FROM events WHERE rowid <= (SELECT rowid FROM events ORDER BY rowid DESC LIMIT 1 OFFSET ?)",
            (MAX_EVENTS,),
        )

    def _append(self, event: Event) -> None:
        db = self._db
        if db is not None:
            with db:
                db.execute(
                    """INSERT INTO events (id,timestamp,source,code,trace_id,job_id,status,elapsed_ms)
                    VALUES (:id,:timestamp,:source,:code,:trace_id,:job_id,:status,:elapsed_ms)""",
                    event.model_dump(),
                )
                self._prune(db, event.timestamp)

    def _fallback(self) -> None:
        self.close()
        self._rows.append(
            Event(
                id=token_hex(8),
                timestamp=int(time()),
                source="system",
                code="storage_unavailable",
                trace_id=None,
                job_id=None,
                status=None,
                elapsed_ms=None,
            )
        )

    def emit(
        self,
        source: Source,
        code: str,
        *,
        trace_id: str | None = None,
        job_id: int | None = None,
        status: int | None = None,
        elapsed_ms: int | None = None,
    ) -> None:
        # Intentionally no argument for text, URL, headers, exceptions or stack traces.
        with self._lock:
            # Sample the clock in insertion order so a slower writer cannot
            # prune a newer record committed by a different worker.
            try:
                event = Event(
                    id=token_hex(8),
                    timestamp=int(time()),
                    source=source,
                    code=code,
                    trace_id=trace_id,
                    job_id=job_id,
                    status=status,
                    elapsed_ms=elapsed_ms,
                )
            except ValidationError:
                return
            self._rows.append(event)
            if self._db is not None:
                try:
                    self._append(event)
                except sqlite3.Error, OSError:
                    # A full disk or damaged log must not fail a successful business operation.
                    self._fallback()

    def recent(self) -> tuple[list[Event], str]:
        cutoff = int(time()) - MAX_AGE
        with self._lock:
            return [
                e for e in reversed(self._rows) if e.timestamp >= cutoff
            ], "disk" if self._db else "memory"

    def close(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            except sqlite3.Error:
                pass
            self._db = None


@contextmanager
def running_journal(folder: Path):
    with closing(Journal(folder)) as journal:
        try:
            yield journal
        except Exception:
            journal.emit("system", "startup_failed")
            raise
