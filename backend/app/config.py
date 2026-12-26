import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    demo: bool = True

    @classmethod
    def load(cls) -> Settings:
        values = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
        if values.get("MARKETFLOW_HOST", "127.0.0.1") != "127.0.0.1":
            raise ValueError("当前版本仅允许绑定 127.0.0.1")
        if values.get("MARKETFLOW_GENERATOR", "mock") != "mock":
            raise ValueError("当前版本不支持连接外部模型")
        folder = values.get("MARKETFLOW_DATA_DIR", "var")
        if not folder:
            raise ValueError("请设置本地数据目录")
        data_dir = (ROOT / folder).resolve()
        if data_dir.is_relative_to(ROOT) and not data_dir.is_relative_to(ROOT / "var"):
            raise ValueError("请将数据库存放在 var 子目录内或仓库外")
        return cls(data_dir, values.get("MARKETFLOW_DEMO", "true") == "true")
