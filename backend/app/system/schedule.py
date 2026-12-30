"""Opt-in daily snapshots. Keep the clock outside the DB that a restore rewinds."""

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread

from app.backup import BackupError, backup
from app.config import DATABASE_NAME
from app.events.store import Journal

from . import backup_files as files

_FILE = "backup-schedule.json"
_BEIJING = timezone(timedelta(hours=8))
# Only one operation can own files.busy. While making a copy, readers see the
# previous report rather than a provisional retry that may never be needed.
_active: tuple[Path, dict] | None = None
_PROBLEMS = {
    None: None,
    "retry": "上次自动备份未确认成功，将在 15 分钟后重试一次。请检查磁盘空间和目录权限。",
    "failed": "自动备份未确认成功，请检查磁盘空间和目录权限，必要时手动备份。",
    "cleanup": "备份已完成，旧自动备份未能全部清理。请检查目录权限。",
    "invalid": "无法读取自动备份设置，已暂停执行。请检查目录权限或重新保存设置。",
}
_ERRORS = (BackupError, OSError, ValueError, sqlite3.Error)


def _now() -> datetime:
    return datetime.now(UTC)


def _next(now: datetime, hour: int) -> int:
    target = now.astimezone(_BEIJING).replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return int(target.timestamp())


def _valid(enabled, hour, keep) -> bool:
    return (
        type(enabled) is bool
        and type(hour) is int
        and 0 <= hour <= 23
        and type(keep) is int
        and 1 <= keep <= 30
    )


def _read(folder: Path) -> dict:
    default = dict(enabled=False, hour=20, keep=7, next_due=None, last_success=None, problem=None)
    try:
        state = files.load_state(folder, _FILE)
        if state == {}:
            return default
        if (
            isinstance(state, dict)
            and state.keys() == default.keys()
            and _valid(state["enabled"], state["hour"], state["keep"])
            and state["enabled"] == (state["next_due"] is not None)
            and all(
                t is None or (type(t) is int and 0 <= t <= 253402300799)
                for t in (state["next_due"], state["last_success"])
            )
            and state["problem"] in (None, "retry", "failed", "cleanup")
        ):
            return state
    except _ERRORS:
        pass
    return default | {"problem": "invalid"}


def status(folder: Path) -> dict:
    active = _active
    state = active[1].copy() if active and active[0] == folder else _read(folder)
    for field in ("next_due", "last_success"):
        if state[field] is not None:
            # Windows' C runtime limits fromtimestamp to a narrower date range.
            instant = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=state[field])
            state[field] = instant.isoformat()
    state["last_error"] = _PROBLEMS[state.pop("problem")]
    return state


def configure(folder: Path, *, enabled: bool, hour: int, keep: int) -> None:
    """Called with the shared operation lock held by the settings endpoint."""
    if not _valid(enabled, hour, keep):
        raise ValueError("请核对备份时间和保留份数。")
    state = _read(folder)
    if not enabled or not state["enabled"] or hour != state["hour"]:
        state.update(next_due=_next(_now(), hour) if enabled else None, problem=None)
    state.update(enabled=enabled, hour=hour, keep=keep)
    files.save_state(folder, _FILE, state)


def _prune(folder: Path, saved: Path, keep: int) -> None:
    pending = files.pending_name(folder)
    others = [
        item for item in files.snapshots(folder) if item.kind == "auto" and item.name != saved.name
    ]
    # Always keep this verified snapshot even if the system clock moved backwards.
    for item in others[keep - 1 :]:
        if item.name != pending:
            path = files.directory(folder) / item.name
            if files.regular(path):
                path.unlink()


def _run(folder: Path, journal: Journal, state: dict, now: datetime) -> None:
    # Reserve a single retry before starting. If the disk fills up or the
    # process stops, the next startup won't create an unbounded set of copies.
    due = _next(now, state["hour"])
    retry = int(now.timestamp()) + 900
    if state["problem"] != "retry" and retry < due:
        state.update(problem="retry", next_due=retry)
    else:
        state.update(problem="failed", next_due=due)
    files.save_state(folder, _FILE, state)
    files.directory(folder)
    if not files.regular(folder / DATABASE_NAME):
        raise BackupError("当前工作区数据库不可用。")
    saved = backup(folder, kind="auto")
    state.update(problem=None, next_due=due, last_success=int(now.timestamp()))
    files.save_state(folder, _FILE, state)
    journal.emit("backup", "backup_created")
    try:
        _prune(folder, saved, state["keep"])
    except _ERRORS:
        state.update(problem="cleanup")
        files.save_state(folder, _FILE, state)
        journal.emit("backup", "backup_failed")


def _tick(folder: Path, journal: Journal) -> None:
    global _active
    state = _read(folder)
    if not state["enabled"] or state["next_due"] > _now().timestamp():
        return
    if not files.busy.acquire(blocking=False):
        return
    try:
        # Settings may have changed while we waited for the lock.
        now = _now()
        state = _read(folder)
        if state["enabled"] and state["next_due"] <= now.timestamp():
            _active = folder, state.copy()
            _run(folder, journal, state, now)
    except _ERRORS:
        journal.emit("backup", "backup_failed")
    finally:
        _active = None
        files.busy.release()


@contextmanager
def running_schedule(folder: Path, journal: Journal):
    stop = Event()

    def poll():
        while not stop.is_set():
            _tick(folder, journal)
            stop.wait(60)

    thread = Thread(target=poll, name="marketflow-backup", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
