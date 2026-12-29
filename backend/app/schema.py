"""Compare SQLite tables and columns with the exact historical MarketFlow revision."""

import sqlite3
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def migration_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    return config


@lru_cache(maxsize=16)
def _required_columns(version: str) -> dict[str, frozenset[str]]:
    # Never pass a user-supplied Alembic expression to upgrade(). Only a literal
    # revision from this checkout may select which local scripts to replay.
    config = migration_config()
    revisions = ScriptDirectory.from_config(config).walk_revisions()
    if not any(version == rev.revision for rev in revisions):
        raise ValueError("无法识别数据库版本，请确认使用的 MarketFlow 版本。")
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, version)
            schema = inspect(connection)
            return {
                table: frozenset(col["name"] for col in schema.get_columns(table))
                for table in schema.get_table_names()
            }
    finally:
        engine.dispose()


def check_schema(db: sqlite3.Connection, version: str) -> None:
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    for table, required in _required_columns(version).items():
        columns = {r[0] for r in db.execute("SELECT name FROM pragma_table_info(?)", (table,))}
        if table not in tables or not required <= columns:
            raise ValueError(f"数据库缺少当前版本所需的表或字段，请检查 {table}。")
