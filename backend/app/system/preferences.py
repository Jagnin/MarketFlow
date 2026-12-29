"""Apply workspace choices inside the boundaries of the local environment."""

from dataclasses import dataclass, replace
from hashlib import sha256

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import MICRO_YUAN, Settings
from app.providers.catalog import ProviderId

from .models import WorkspaceSettings

FEN = MICRO_YUAN // 100


class Preferences(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    generator: ProviderId
    planning_generator: ProviderId | None = None
    daily_limit: int = Field(ge=0, lt=1_000_000 * MICRO_YUAN)
    monthly_limit: int = Field(ge=0, lt=1_000_000 * MICRO_YUAN)
    local_art: bool

    @classmethod
    def public(cls, base: Settings):
        return cls(
            generator=base.target().id,
            planning_generator=base.target(planning=True).id if base.planning_generator else None,
            daily_limit=base.daily_budget,
            monthly_limit=base.monthly_budget,
            local_art=base.local_art,
        )

    def check(self, limits: Preferences, base: Settings) -> None:
        for name in (self.generator, self.planning_generator):
            if name and base.resolve(name).problem:
                raise HTTPException(403, "本机尚未授权该供应商或配置不完整，请检查系统设置。")
        if self.local_art and not limits.local_art:
            raise HTTPException(403, "本机配置已关闭绘图，无法在网页启用。")
        if self.daily_limit % FEN or self.monthly_limit % FEN:
            raise HTTPException(422, "预算请精确到分，最多两位小数。")
        if self.daily_limit > limits.daily_limit or self.monthly_limit > limits.monthly_limit:
            raise HTTPException(422, "预算不能超过本机配置的每日或每月上限。")


class Change(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: str = Field(min_length=1, max_length=120)
    preferences: Preferences | None


@dataclass(frozen=True)
class Snapshot:
    version: str
    defaults: Preferences
    effective: Settings
    customized: bool


def base_settings(request: Request) -> Settings:
    state = request.app.state
    return load_base(state.settings, state.reload_writing)


def load_base(original: Settings, reload: bool) -> Settings:
    if not reload:
        return original
    try:
        updated = Settings.load()
    except ValueError, OSError:
        raise HTTPException(503, "本地配置有误，请核对 .env 中的模式、密钥格式和预算。") from None
    if updated.data_dir != original.data_dir:
        raise HTTPException(409, "数据目录已变更，请重启 MarketFlow 后再操作。")
    return replace(updated, reload_on_dispatch=True)


def snapshot(db: Session, base: Settings) -> Snapshot:
    row = db.get(WorkspaceSettings, 1, populate_existing=True)
    defaults = Preferences.public(base)
    revision = row.revision if row else 0
    # Optimistic concurrency covers edits to both the row and nonsecret host limits.
    # Cover destination/model/rate edits without exposing a digest of any credential.
    public = [defaults.model_dump_json(), *(p.public().model_dump_json() for p in base.providers)]
    version = f"{revision}-" + sha256("\n".join(public).encode()).hexdigest()[:24]
    customized = row is not None and row.preferences is not None
    try:
        selected = Preferences.model_validate(row.preferences) if customized else defaults
    except ValidationError:
        raise HTTPException(503, "工作区设置格式异常，请检查数据库和备份。") from None
    # A lower host ceiling must apply even to old or restored workspace settings.
    effective = replace(
        base,
        generator=selected.generator,
        planning_generator=selected.planning_generator,
        daily_budget=min(base.daily_budget, selected.daily_limit),
        monthly_budget=min(base.monthly_budget, selected.monthly_limit),
        local_art=base.local_art and selected.local_art,
        billing_revision=row.billing_revision if row else 0,
    )
    return Snapshot(version, defaults, effective, customized)


def effective_settings(request: Request, db: Session) -> Settings:
    return snapshot(db, base_settings(request)).effective


def save(db: Session, base: Settings, change: Change) -> Snapshot:
    db.execute(text("BEGIN IMMEDIATE"))
    current = snapshot(db, base)
    if change.version != current.version:
        raise HTTPException(409, "设置已在别处更新，请重新读取后再修改。")
    choice = change.preferences
    if choice is not None:
        choice.check(current.defaults, base)
    row = db.get(WorkspaceSettings, 1)
    if not row:
        row = WorkspaceSettings(id=1, revision=0, billing_revision=0)
        db.add(row)
    # Changing drawing alone must not disturb an approved batch of text requests.
    before = Preferences.public(current.effective)
    after = choice or current.defaults
    if before.model_dump(exclude={"local_art"}) != after.model_dump(exclude={"local_art"}):
        row.billing_revision += 1
    row.preferences = choice.model_dump() if choice is not None else None
    row.revision += 1
    db.flush()
    result = snapshot(db, base)
    db.commit()
    return result


def billing_changed(db: Session, approved: Settings) -> bool:
    """Check while holding the same SQLite write lock as reservation or dispatch."""
    if approved.reload_on_dispatch:
        try:
            current = snapshot(db, load_base(approved, True)).effective
        except HTTPException:
            return True
        return not current.matches(approved)
    revision = db.scalar(
        select(WorkspaceSettings.billing_revision).where(WorkspaceSettings.id == 1)
    )
    return (revision or 0) != approved.billing_revision


def check_billing(db: Session, approved: Settings) -> None:
    if billing_changed(db, approved):
        raise HTTPException(409, "模型或预算已调整，请重新预览并确认。")
