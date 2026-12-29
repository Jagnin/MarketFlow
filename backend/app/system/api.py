"""Global settings API. Only the explicit public view models leave the process."""

import platform
import shutil
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app import __version__
from app.art import engine
from app.config import DATABASE_NAME
from app.db import Database
from app.jobs.models import Job
from app.jobs.state import ACTIVE, now
from app.providers import client
from app.providers.catalog import ProviderId, ProviderInfo
from app.schema import check_schema
from app.writing import service
from app.writing.schemas import Budget

from .preferences import Change, Preferences, Snapshot, base_settings, save, snapshot

router = APIRouter(prefix="/api/settings")


class Overview(BaseModel):
    version: str
    defaults: Preferences
    effective: Preferences
    customized: bool
    budget: Budget
    model: str
    providers: list[ProviderInfo]
    installed: bool
    app_version: str
    schema_version: str


def overview(request: Request, db: Database, current: Snapshot) -> Overview:
    return Overview(
        version=current.version,
        defaults=current.defaults,
        effective=Preferences.public(current.effective),
        customized=current.customized,
        budget=service.budget(db, current.effective, service.timestamp()),
        model=current.effective.target().model,
        providers=[option.public() for option in current.effective.providers],
        installed=current.defaults.local_art and engine.installed(),
        app_version=__version__,
        schema_version=request.app.state.schema_version,
    )


@router.get("")
def read_settings(request: Request, db: Database) -> Overview:
    return overview(request, db, snapshot(db, base_settings(request)))


@router.post("")
def change_settings(request: Request, db: Database, change: Change) -> Overview:
    result = overview(request, db, save(db, base_settings(request), change))
    request.state.event_code = "settings_saved" if change.preferences else "settings_reset"
    return result


class Probe(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str = Field(min_length=1, max_length=120)
    confirmed: StrictBool


@router.post("/providers/{provider_id}/check")
def check_provider(request: Request, provider_id: ProviderId, data: Probe, db: Database):
    if not data.confirmed:
        raise HTTPException(403, "请先确认查询模型列表和目标地址。")
    current = snapshot(db, base_settings(request))
    if current.version != data.version:
        raise HTTPException(409, "供应商配置已变化，请刷新设置并重新核对。")
    provider = current.effective.resolve(provider_id)
    if not provider.enabled:
        raise HTTPException(403, "供应商未授权或未配置，本机模板无需查询。")
    db.rollback()  # Do not hold a database connection during network I/O.
    problem = client.check_model(provider)
    if problem:
        raise HTTPException(502, problem)
    request.state.event_code = "provider_checked"
    return {"model": provider.model}


@router.get("/diagnostics")
def diagnostics(request: Request, db: Database):
    # Independent of any optional credentials. Never invoke GPU commands or providers.
    state = request.app.state
    directory = state.settings.data_dir
    try:
        db.execute(text("BEGIN"))
        version = db.scalars(text("SELECT version_num FROM alembic_version LIMIT 2")).all()
        if version != [state.schema_version]:
            raise HTTPException(503, "数据库版本不符，请核对迁移和备份。")
        if db.scalar(text("PRAGMA quick_check(1)")) != "ok":
            raise HTTPException(503, "数据库快速检查未通过，请核对备份。")
        if db.execute(text("PRAGMA foreign_key_check")).first() is not None:
            raise HTTPException(503, "数据库存在缺失的关联记录，请核对备份。")
        check_schema(db.connection().connection.driver_connection, state.schema_version)
        active = db.scalar(select(func.count(Job.id)).where(Job.status.in_(ACTIVE)))
        db.rollback()
        size = (directory / DATABASE_NAME).stat().st_size
        free = shutil.disk_usage(directory).free
    except ValueError, OSError, sqlite3.Error, DBAPIError:
        raise HTTPException(503, "本机诊断未完成，请检查数据库、磁盘空间及目录权限。") from None
    return {
        "app_version": __version__,
        "schema_version": state.schema_version,
        "python_version": platform.python_version(),
        "sqlite_version": sqlite3.sqlite_version,
        "database_bytes": size,
        "free_bytes": free,
        "active_jobs": active,
        "checked_at": now(),
    }
