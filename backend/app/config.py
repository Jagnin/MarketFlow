import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
MICRO_YUAN = 1_000_000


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

    @classmethod
    def load(cls) -> Settings:
        env = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
        values = {**env, **os.environ}
        if values.get("MARKETFLOW_HOST", "127.0.0.1") != "127.0.0.1":
            raise ValueError("当前版本仅允许绑定 127.0.0.1")
        mode = values.get("MARKETFLOW_GENERATOR", "mock")
        if mode not in {"mock", "deepseek"}:
            raise ValueError("MARKETFLOW_GENERATOR 仅支持 mock 或 deepseek。")
        key = (values.get("DEEPSEEK_API_KEY") or "").strip() if mode == "deepseek" else ""
        if key and not re.fullmatch(r"[!-~]{1,512}", key):
            raise ValueError("DeepSeek 密钥格式有误，请检查本机配置。")
        folder = values.get("MARKETFLOW_DATA_DIR", "var")
        if not folder:
            raise ValueError("请设置本地数据目录")
        data_dir = (ROOT / folder).resolve()
        if data_dir.is_relative_to(ROOT) and not data_dir.is_relative_to(ROOT / "var"):
            raise ValueError("请将数据库存放在 var 子目录内或仓库外")
        return cls(
            data_dir,
            values.get("MARKETFLOW_DEMO", "true") == "true",
            key,
            budget(values.get("MARKETFLOW_DAILY_BUDGET", "1.00")),
            budget(values.get("MARKETFLOW_MONTHLY_BUDGET", "20.00")),
            values.get("MARKETFLOW_LOCAL_ART", "auto").strip().lower() == "auto",
        )
