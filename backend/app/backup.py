"""Verified, single-file SQLite snapshots. Never write through the source connection."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal
from uuid import uuid4

from .config import DATABASE_NAME, data_directory
from .schema import check_schema


class BackupError(RuntimeError):
    """Safe to display without the underlying SQLite error or file contents."""


@contextmanager
def _read_only(path: Path):
    if not path.is_file():
        raise BackupError("找不到数据库文件，请核对路径。")
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as source:
        source.execute("PRAGMA trusted_schema=OFF")
        source.execute("BEGIN")
        yield source


def _verify(db: sqlite3.Connection) -> str:
    if db.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",):
        raise BackupError("SQLite 完整性检查失败。")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise BackupError("数据库存在缺失的关联记录。")
    if not db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='alembic_version'"
    ).fetchone():
        raise BackupError("文件缺少 MarketFlow 的版本信息。")
    versions = db.execute("SELECT version_num FROM alembic_version LIMIT 2").fetchall()
    if len(versions) != 1:
        raise BackupError("无法识别数据库版本，请确认使用的 MarketFlow 版本。")
    try:
        check_schema(db, versions[0][0])
    except ValueError as error:
        raise BackupError(str(error)) from None
    return versions[0][0]


def verify(path: Path) -> str:
    with _read_only(path) as source:
        return _verify(source)


def _copy(source: Path, target: Path) -> None:
    # sqlite3.backup retries SQLITE_BUSY internally, even after connect's timeout.
    last_progress = monotonic()

    def progress(status: int, _left: int, _total: int) -> None:
        nonlocal last_progress
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            if monotonic() - last_progress >= 5:
                raise BackupError("数据库持续忙碌，请停止其他写入后重试。")
        else:
            last_progress = monotonic()

    with _read_only(source) as src, closing(sqlite3.connect(target)) as dest:
        src.backup(dest, pages=256, progress=progress, sleep=0.05)
        # A WAL database must also yield a self-contained, portable snapshot.
        dest.execute("PRAGMA journal_mode=DELETE")
    verify(target)


def backup(
    directory: Path,
    *,
    before_upgrade: bool = False,
    kind: Literal["manual", "auto", "pre-restore"] = "manual",
) -> Path:
    source = directory / DATABASE_NAME
    if not source.is_file():
        raise BackupError("找不到待备份的数据库，请核对数据目录。")
    backups = directory / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    tag = "pre-upgrade" if before_upgrade else kind
    destination = backups / f"marketflow-{tag}-{stamp}-{uuid4().hex[:12]}.sqlite3"
    with TemporaryDirectory(dir=backups) as tmp:
        snapshot = Path(tmp) / DATABASE_NAME
        _copy(source, snapshot)
        snapshot.rename(destination)
    return destination


def pause_restored_feeds(snapshot: Path) -> None:
    """An old snapshot may predate revocation of a subscription's network access."""
    with closing(sqlite3.connect(snapshot)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='feed_subscriptions'"
        ).fetchone():
            db.execute(
                "UPDATE feed_subscriptions SET paused=1, next_at=NULL, version=version+1 "
                "WHERE interval_hours>0 AND paused=0"
            )
            db.commit()


def restore(source: Path, directory: Path) -> Path:
    """Restore to a fresh directory only. Never replace an active database."""
    directory = data_directory(directory)
    if directory.exists():
        raise BackupError("恢复目标已存在，请指定一个新的目录。")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        snapshot = Path(tmp) / DATABASE_NAME
        _copy(source, snapshot)
        pause_restored_feeds(snapshot)
        verify(snapshot)
        # Exclusive creation also handles two concurrent restores to the same target.
        directory.mkdir(mode=0o700)
        destination = directory / DATABASE_NAME
        snapshot.rename(destination)
    return destination
