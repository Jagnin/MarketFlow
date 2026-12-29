"""Workspace-only backup management. Never accept a directory or expose file contents."""

import re
import sqlite3
import stat
from contextlib import contextmanager
from datetime import UTC, datetime
from os import stat_result
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.backup import BackupError, backup, verify
from app.config import DATABASE_NAME

router = APIRouter(prefix="/api/settings/backups")
_busy = Lock()
_filename = re.compile(
    r"marketflow-(manual|pre-upgrade)-([0-9]{8}T[0-9]{6}Z)-[a-f0-9]{12}\.sqlite3"
)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=80)


class Snapshot(BaseModel):
    name: str
    kind: Literal["manual", "pre-upgrade"]
    created_at: datetime
    size_bytes: int


def _redirected(info: stat_result) -> bool:
    # A Windows junction can look like an ordinary directory even to is_symlink().
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _directory(request: Request) -> Path:
    folder = request.app.state.settings.data_dir / "backups"
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return folder  # Only backup() creates it, after explicit confirmation.
    if _redirected(info) or not stat.S_ISDIR(info.st_mode):
        raise HTTPException(409, "备份目录不可用，请检查本机数据目录下的 backups 文件夹。")
    return folder


def _regular(path: Path) -> stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if _redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return None
    return info


def _snapshot(folder: Path, name: str) -> Snapshot | None:
    match = _filename.fullmatch(name)
    if not match:
        return None
    kind, stamp = match.groups()
    try:
        created = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None
    info = _regular(folder / name)
    if not info:
        return None
    return Snapshot(name=name, kind=kind, created_at=created, size_bytes=info.st_size)


@contextmanager
def _exclusive():
    if not _busy.acquire(blocking=False):
        raise HTTPException(409, "正在备份或校验数据，请等待当前操作完成。")
    try:
        yield
    finally:
        _busy.release()


@router.get("")
def snapshots(request: Request):
    try:
        folder = _directory(request)
        items = [item for entry in folder.iterdir() if (item := _snapshot(folder, entry.name))]
    except FileNotFoundError:
        items = []
    except OSError:
        raise HTTPException(503, "无法读取备份列表，请检查本机目录权限。") from None
    items.sort(key=lambda item: (item.created_at, item.name), reverse=True)
    return {"items": items[:20], "total": len(items)}


@router.post("", status_code=201)
def create_snapshot(request: Request, body: Confirm) -> Snapshot:
    if not body.confirmed:
        raise HTTPException(403, "请先确认在本机保存工作区备份。")
    with _exclusive():
        try:
            folder = _directory(request)
            if not _regular(folder.parent / DATABASE_NAME):
                raise HTTPException(409, "当前工作区数据库不可用，已停止备份。")
            saved = backup(folder.parent)
            result = _snapshot(folder, saved.name)
            if not result:
                raise HTTPException(503, "无法确认备份文件，请刷新列表并检查本机目录。")
            return result
        except BackupError, OSError, sqlite3.Error, ValueError:
            raise HTTPException(
                503, "备份失败，请检查本机磁盘空间、目录权限及数据库状态。"
            ) from None


@router.post("/verify")
def verify_snapshot(request: Request, body: Selection):
    with _exclusive():
        try:
            folder = _directory(request)
            item = _snapshot(folder, body.name)
            if not item:
                raise HTTPException(404, "该工作区中找不到此备份，请刷新列表。")
            version = verify(folder / item.name)
            return {"name": item.name, "schema_version": version}
        except BackupError, OSError, sqlite3.Error, ValueError:
            raise HTTPException(
                422, "备份校验未通过，请检查文件状态和版本，暂勿用于恢复。"
            ) from None
