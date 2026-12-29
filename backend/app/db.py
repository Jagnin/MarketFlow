import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import Depends, Request
from sqlalchemy import URL, Engine, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session

from .backup import BackupError, backup
from .config import DATABASE_NAME
from .schema import check_schema, migration_config


class Base(DeclarativeBase):
    pass


def session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


Database = Annotated[Session, Depends(session)]


def connect(data_dir: Path) -> Engine:
    data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(data_dir / DATABASE_NAME)),
        connect_args={"check_same_thread": False, "timeout": 5},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def migrate(engine: Engine) -> str:
    config = migration_config()
    head = ScriptDirectory.from_config(config).get_current_head()
    if not head:
        raise BackupError("未找到数据库迁移脚本，已停止启动。")
    with engine.begin() as connection:
        # Reserve the writer slot before inspecting the version. A separate
        # read-only backup connection sees exactly the state we are upgrading.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        versions = MigrationContext.configure(connection).get_current_heads()
        if versions == (head,):
            check_schema(connection.connection.driver_connection, head)
            return head
        if versions:
            try:
                backup(Path(engine.url.database).parent, before_upgrade=True)
            except BackupError, OSError, sqlite3.Error:
                raise BackupError(
                    "升级前备份或校验失败，已停止升级。请检查版本、磁盘空间和目录权限。"
                ) from None
        elif set(inspect(connection).get_table_names()) - {"alembic_version"}:
            raise BackupError("已有数据表但缺少版本记录，已停止升级，请先核对数据库。")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    return head
