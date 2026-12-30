"""Local snapshots and explicitly confirmed offline recovery."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.backup import BackupError, backup, verify
from app.config import DATABASE_NAME
from app.db import Database
from app.jobs.models import Job
from app.jobs.state import ACTIVE

from . import backup_files as files
from . import recovery, schedule

router = APIRouter(prefix="/api/settings/backups")
_ERRORS = (BackupError, OSError, sqlite3.Error, ValueError)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=80)


class Restore(Selection):
    confirmed: bool


class Plan(Confirm):
    enabled: bool
    hour: int = Field(ge=0, le=23)
    keep: int = Field(ge=1, le=30)


def _directory(folder: Path) -> Path:
    try:
        return files.directory(folder)
    except BackupError:
        raise HTTPException(
            409, "备份目录不可用，请检查本机数据目录下的 backups 文件夹。"
        ) from None


def _source(folder: Path, name: str) -> Path:
    path = _directory(folder)
    if not files.snapshot(path, name):
        raise HTTPException(404, "该工作区中找不到此备份，请刷新列表。")
    return path / name


@contextmanager
def _exclusive(confirmed: bool):
    if not confirmed:
        raise HTTPException(403, "请先确认本机备份操作。")
    if not files.busy.acquire(blocking=False):
        raise HTTPException(409, "其他备份操作正在进行，请等待完成。")
    try:
        yield
    except _ERRORS:
        raise HTTPException(503, "操作未完成，请检查磁盘空间、文件权限及数据库状态。") from None
    finally:
        files.busy.release()


@router.get("")
def snapshots(
    request: Request, offset: int = Query(0, ge=0, le=10_000_000), kind: files.Kind | None = None
):
    try:
        items = files.snapshots(request.app.state.settings.data_dir)
    except BackupError:
        raise HTTPException(
            409, "备份目录不可用，请检查本机数据目录下的 backups 文件夹。"
        ) from None
    except OSError:
        raise HTTPException(503, "无法读取备份列表，请检查本机目录权限。") from None
    if kind:
        items = [item for item in items if item.kind == kind]
    return {"items": items[offset : offset + 20], "total": len(items)}


@router.post("", status_code=201)
def create_snapshot(request: Request, body: Confirm) -> files.Snapshot:
    with _exclusive(body.confirmed):
        folder = request.app.state.settings.data_dir
        path = _directory(folder)
        if not files.regular(folder / DATABASE_NAME):
            raise HTTPException(409, "当前工作区数据库不可用，已停止备份。")
        saved = backup(folder)
        result = files.snapshot(path, saved.name)
        if not result:
            raise HTTPException(503, "无法确认备份文件，请刷新列表并检查本机目录。")
        return result


@router.post("/verify")
def verify_snapshot(request: Request, body: Selection):
    with _exclusive(True):
        try:
            path = _source(request.app.state.settings.data_dir, body.name)
            return {"name": path.name, "schema_version": verify(path)}
        except _ERRORS:
            raise HTTPException(
                422, "备份校验未通过，请检查文件状态和版本，暂勿用于恢复。"
            ) from None


@router.get("/status")
def status(request: Request):
    folder = request.app.state.settings.data_dir
    try:
        return {"schedule": schedule.status(folder), **recovery.status(folder)}
    except _ERRORS:
        raise HTTPException(503, "无法读取本机备份状态，请检查数据目录和文件权限。") from None


@router.post("/schedule")
def configure(request: Request, body: Plan):
    with _exclusive(body.confirmed):
        folder = request.app.state.settings.data_dir
        if body.enabled:
            _directory(folder)
        schedule.configure(folder, enabled=body.enabled, hour=body.hour, keep=body.keep)
        request.state.event_code = "backup_schedule"
        return status(request)


@router.post("/restore")
def restore(request: Request, body: Restore, db: Database):
    with _exclusive(body.confirmed):
        folder = request.app.state.settings.data_dir
        if files.pending_name(folder):
            raise HTTPException(409, "已有待恢复的备份，请先取消。")
        if db.scalar(select(Job.id).where(Job.status.in_(ACTIVE)).limit(1)) is not None:
            raise HTTPException(409, "请先等待后台任务结束，再确认恢复。")
        db.rollback()
        try:
            recovery.queue(folder, _source(folder, body.name))
        except BackupError, sqlite3.Error, ValueError:
            raise HTTPException(422, "备份无法用于恢复，请检查文件完整性和版本。") from None
        request.app.state.writes.pending = True
        request.state.event_code = "restore_pending"
        return status(request)


@router.post("/cancel")
def cancel(request: Request, body: Restore):
    with _exclusive(body.confirmed):
        folder = request.app.state.settings.data_dir
        if files.pending_name(folder) != body.name:
            raise HTTPException(409, "待恢复记录已变化，请刷新后核对。")
        files.save_state(folder, files.RESTORE_STATE, {})
        request.app.state.writes.pending = False
        request.state.event_code = "restore_cancelled"
        return status(request)
