"""Offline cutover only, under the workspace lock before the first DB connection."""

import hashlib
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from app.backup import BackupError, backup, pause_restored_feeds, verify
from app.config import DATABASE_NAME
from app.db import connect, migrate
from app.events.store import Journal

from .backup_files import (
    RESTORE_STATE,
    busy,
    directory,
    filename,
    load_state,
    regular,
    save_state,
    snapshot,
)

MESSAGES = {
    "applied": "恢复成功。原工作区已保存为「恢复前」备份。请核对稿件、发布记录和实际费用。",
    "failed": "恢复失败，原工作区保持不变。请检查备份、数据库、可用空间及目录权限。",
    "applying": "上次恢复结果未能确认。请核对当前数据与「恢复前」备份，不会自动重试。",
}


def status(folder: Path) -> dict:
    record = load_state(folder, RESTORE_STATE)
    result = pending = None
    if record:
        name = record.get("name")
        phase = record.get("phase")
        if not isinstance(name, str) or not filename.fullmatch(name):
            raise BackupError("恢复记录无效。")
        if phase == "pending":
            pending = name
        elif isinstance(phase, str) and phase in MESSAGES and isinstance(record.get("at"), str):
            result = {
                "name": name,
                "success": phase == "applied",
                "message": MESSAGES[phase],
                "at": datetime.fromisoformat(record["at"]).isoformat(),
            }
        else:
            raise BackupError("恢复记录无效。")
    return {"pending": pending, "result": result}


def _standalone(path: Path) -> None:
    if not regular(path):
        raise BackupError("数据库不可用。")
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        raise BackupError("数据库仍在使用或存在附属日志。")


def _digest(path: Path) -> str:
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def queue(folder: Path, source: Path) -> None:
    _standalone(source)
    digest = _digest(source)
    verify(source)
    save_state(folder, RESTORE_STATE, {"phase": "pending", "name": source.name, "digest": digest})


def _install(folder: Path, name: str, digest: str) -> None:
    backups = directory(folder)
    if not snapshot(backups, name):
        raise BackupError("找不到指定备份。")
    source = backups / name
    live = folder / DATABASE_NAME
    _standalone(source)
    _standalone(live)
    # All validation and any schema upgrade happen on a private same-volume copy.
    # The original snapshot and current database are never opened for writing.
    with TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as tmp:
        staging = Path(tmp)
        candidate = staging / DATABASE_NAME
        shutil.copyfile(source, candidate)
        if _digest(candidate) != digest:
            raise BackupError("备份已变动。")
        verify(candidate)
        engine = connect(staging)
        try:
            migrate(engine)
        finally:
            engine.dispose()
        pause_restored_feeds(candidate)
        _standalone(candidate)
        verify(candidate)
        with candidate.open("r+b") as file:
            os.fsync(file.fileno())
        backup(folder, kind="pre-restore")
        _standalone(live)
        candidate.replace(live)


def apply_pending(folder: Path, journal: Journal) -> None:
    """Consume the instruction before cutover. A crash must never replay a restore."""
    with busy:
        try:
            record = load_state(folder, RESTORE_STATE)
            if record.get("phase") != "pending":
                return
            name = record.get("name")
            if not isinstance(name, str) or not filename.fullmatch(name):
                raise BackupError("恢复记录无效。")
            progress = {"name": name, "at": datetime.now(UTC).isoformat(), "phase": "applying"}
            save_state(folder, RESTORE_STATE, progress)
        except (BackupError, OSError) as exc:
            # Do not allow new writes followed by a delayed restore when disk access returns.
            raise BackupError("请检查数据目录的 backup-restore.json 文件和磁盘权限。") from exc
        try:
            _install(folder, name, record.get("digest"))
        except Exception:
            # Also covers arbitrary Alembic migration failures, all before replacement.
            progress["phase"] = "failed"
            journal.emit("backup", "restore_failed")
        else:
            progress["phase"] = "applied"
            journal.emit("backup", "restore_applied")
        try:
            save_state(folder, RESTORE_STATE, progress)
        except BackupError, OSError:
            journal.emit("backup", "restore_unconfirmed")
