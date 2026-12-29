import os
import re
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values

from .providers.catalog import DEEPSEEK, TEMPLATE, Provider, ProviderId
from .providers.configuration import load_profiles

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
MICRO_YUAN = 1_000_000
DATABASE_NAME = "marketflow.sqlite3"


def data_directory(folder: str | Path | None) -> Path:
    if not folder:
        raise ValueError("请设置本地数据目录")
    directory = (ROOT / folder).resolve()
    if directory.is_relative_to(ROOT) and not directory.is_relative_to(ROOT / "var"):
        raise ValueError("请将数据库存放在 var 子目录内或仓库外")
    return directory


def budget(value: str | None) -> int:
    if not value or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", value):
        raise ValueError("请设置有效的人民币预算，最多六位整数、两位小数。")
    return int(Decimal(value) * MICRO_YUAN)


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    demo: bool = True
    deepseek_key: str = field(default="", repr=False)
    daily_budget: int = MICRO_YUAN
    monthly_budget: int = 20 * MICRO_YUAN
    local_art: bool = False
    billing_revision: int = 0
    generator: ProviderId | None = None
    planning_generator: ProviderId | None = None
    profiles: tuple[Provider, ...] = field(default_factory=lambda: load_profiles({})[2])
    reload_on_dispatch: bool = False

    @property
    def providers(self) -> tuple[Provider, ...]:
        deepseek = (
            replace(DEEPSEEK, key=self.deepseek_key, problem="") if self.deepseek_key else DEEPSEEK
        )
        return (TEMPLATE, deepseek, *self.profiles)

    def resolve(self, name: ProviderId) -> Provider:
        return next(option for option in self.providers if option.id == name)

    def target(self, *, planning: bool = False) -> Provider:
        name = (self.planning_generator if planning else None) or self.generator
        selected = self.resolve(name or ("deepseek" if self.deepseek_key else "mock"))
        return selected if selected.enabled else TEMPLATE

    def matches(self, approved: Settings) -> bool:
        return (
            self.billing_revision == approved.billing_revision
            and self.daily_budget == approved.daily_budget
            and self.monthly_budget == approved.monthly_budget
            and self.target() == approved.target()
            and self.target(planning=True) == approved.target(planning=True)
        )

    @classmethod
    def load(cls) -> Settings:
        # The installed edition has a separate, persistent home. Never implicitly
        # adopt an API key, paid provider or data directory from a developer shell.
        desktop = os.environ.get("MARKETFLOW_DESKTOP_HOME")
        home = Path(desktop) if desktop else ROOT
        env = dotenv_values(home / ".env", encoding="utf-8-sig", interpolate=False)
        values = dict(env) if desktop else {**env, **os.environ}
        if values.get("MARKETFLOW_HOST", "127.0.0.1") != "127.0.0.1":
            raise ValueError("当前版本仅允许绑定 127.0.0.1")
        mode, key, profiles = load_profiles(values)
        return cls(
            data_directory(home / "var" if desktop else values.get("MARKETFLOW_DATA_DIR", "var")),
            values.get("MARKETFLOW_DEMO", "true") == "true",
            key,
            budget(values.get("MARKETFLOW_DAILY_BUDGET", "1.00")),
            budget(values.get("MARKETFLOW_MONTHLY_BUDGET", "20.00")),
            values.get("MARKETFLOW_LOCAL_ART", "auto").strip().lower() == "auto",
            generator=mode,
            profiles=profiles,
        )
