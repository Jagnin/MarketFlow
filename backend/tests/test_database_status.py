import sqlite3
from contextlib import closing

import pytest
import test_library as library

from app.config import DATABASE_NAME

HEALTH = "/api/health"


def test_health_reads_workspace_and_detects_schema_change(tmp_path):
    with library.workspace(tmp_path) as client:
        response = client.get(HEALTH)
        assert response.json() == {"status": "ok", "app": "MarketFlow"}
        assert response.headers["cache-control"] == "no-store"
        with client.app.state.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM alembic_version")
        assert client.get(HEALTH).status_code == 503


def test_health_does_not_expose_raw_database_errors(tmp_path):
    with library.workspace(tmp_path) as client:
        with client.app.state.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE products")
        response = client.get(HEALTH)
        assert response.status_code == 503
        assert response.headers["cache-control"] == "no-store"
        assert "products" not in response.text
        assert "SELECT" not in response.text
        assert str(tmp_path) not in response.text


@pytest.mark.parametrize("mode", ["EXCLUSIVE", "IMMEDIATE"])
def test_lock_is_reported_without_retry_or_duplicate(tmp_path, mode, caplog):
    with library.workspace(tmp_path) as client:
        with client.app.state.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA busy_timeout=5")
        with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as blocker:
            blocker.execute("BEGIN " + mode)
            if mode == "EXCLUSIVE":
                assert client.get(HEALTH).status_code == 503
            answer = client.post(library.BASE, json={"name": "不该出现在日志里的名称"})
            assert answer.status_code == 503
            assert "正忙" in answer.json()["detail"]
            assert "不该出现在日志里的名称" not in answer.text + caplog.text
            blocker.rollback()
        assert client.get(HEALTH).status_code == 200
        assert client.get(library.BASE).json() == []
        library.product(client, "解锁后写入")
        assert len(client.get(library.BASE).json()) == 1
