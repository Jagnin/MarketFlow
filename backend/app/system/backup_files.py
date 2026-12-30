"""Shared local backup inventory and small atomic workspace state files."""

import json
import os
import re
import stat
from datetime import UTC, datetime
from os import stat_result
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Literal

from pydantic import BaseModel

from app.backup import BackupError

busy = Lock()
RESTORE_STATE = "backup-restore.json"
Kind = Literal["manual", "auto", "pre-upgrade", "pre-restore"]
filename = re.compile(
    r"marketflow-(manual|auto|pre-upgrade|pre-restore)-([0-9]{8}T[0-9]{6}Z)-[a-f0-9]{12}\.sqlite3"
)


class Snapshot(BaseModel):
    name: str
    kind: Kind
    created_at: datetime
    size_bytes: int


def _redirected(info: stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def directory(folder: Path) -> Path:
    path = folder / "backups"
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    if _redirected(info) or not stat.S_ISDIR(info.st_mode):
        raise BackupError("备份目录不可用，请检查本机数据目录下的 backups 文件夹。")
    return path


def regular(path: Path) -> stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if _redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return None
    return info


def snapshot(backups: Path, name: str) -> Snapshot | None:
    match = filename.fullmatch(name)
    if not match:
        return None
    kind, stamp = match.groups()
    try:
        created = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None
    info = regular(backups / name)
    if not info:
        return None
    return Snapshot(name=name, kind=kind, created_at=created, size_bytes=info.st_size)


def snapshots(folder: Path) -> list[Snapshot]:
    path = directory(folder)
    try:
        items = [item for entry in path.iterdir() if (item := snapshot(path, entry.name))]
    except FileNotFoundError:
        return []
    return sorted(items, key=lambda item: (item.created_at, item.name), reverse=True)


def _state_file(folder: Path, name: str) -> Path:
    path = folder / name
    try:
        path.lstat()
    except FileNotFoundError:
        return path
    if not regular(path):
        raise BackupError("请检查本机备份设置文件。")
    return path


def load_state(folder: Path, filename: str) -> dict:
    try:
        with _state_file(folder, filename).open("rb") as src:
            raw = src.read(16385)
    except FileNotFoundError:
        return {}
    try:
        if len(raw) <= 16384 and isinstance(data := json.loads(raw), dict):
            return data
    except ValueError, RecursionError:
        pass
    raise BackupError("备份设置文件格式异常。")


def save_state(folder: Path, filename: str, data: dict) -> None:
    target = _state_file(folder, filename)
    temp = NamedTemporaryFile(dir=folder, delete=False)
    path = Path(temp.name)
    try:
        with temp:
            temp.write(json.dumps(data, ensure_ascii=False).encode())
            temp.flush()
            os.fsync(temp.fileno())
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)


def pending_name(folder: Path) -> str | None:
    data = load_state(folder, RESTORE_STATE)
    if data.get("phase") != "pending":
        return None
    name = data.get("name")
    if not isinstance(name, str) or not filename.fullmatch(name):
        raise BackupError("待恢复的文件名无效。")
    return name
