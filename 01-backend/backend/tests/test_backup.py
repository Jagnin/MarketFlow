"""Exercise real SQLite files, including a live WAL and old Alembic schemas."""

import sqlite3
from contextlib import closing

import pytest
import test_library as library
import test_review as review
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy.exc import OperationalError

from app import db
from app.backup import BackupError, backup, restore, verify
from app.config import DATABASE_NAME, ROOT
from app.schema import migration_config
from maintenance import main


def previous_schema(folder):
    engine = db.connect(folder)
    config = migration_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0010_planning")
        connection.exec_driver_sql(
            "INSERT INTO products(name, name_key, demo) VALUES ('旧产品', '旧产品', 0)"
        )
        connection.commit()
    engine.dispose()


def test_snapshot_round_trip_keeps_approved_export_and_leaves_live_workspace(tmp_path):
    live = tmp_path / "工作区 #1"
    with review.workspace(live) as client:
        assert client.post(review.BASE + "/drafts/batch/template", json=review.BATCH).is_success
        approved = review.approve(client)
        url = review.ITEM + "/export"
        exported = client.post(url, json=approved).json()
        assert not (live / "backups").exists()
        first = backup(live)
        library.product(client, "只在第二份中")
        second = backup(live)
    assert first != second
    assert (
        verify(first)
        == verify(second)
        == ScriptDirectory.from_config(migration_config()).get_current_head()
    )
    restored = tmp_path / "恢复目录"
    assert restore(first, restored) == restored / DATABASE_NAME
    with review.workspace(restored) as client:
        assert len(client.get(library.BASE).json()) == 2
        assert client.post(url, json=approved).json() == exported
    with review.workspace(live) as client:
        assert len(client.get(library.BASE).json()) == 3
    with pytest.raises(BackupError, match="已存在"):
        restore(first, live)
    with pytest.raises(ValueError, match="var"):
        restore(first, ROOT / "frontend" / "private-restore")


def test_online_backup_includes_committed_wal_records_only(tmp_path):
    with library.workspace(tmp_path):
        pass
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        writer.execute("PRAGMA wal_autocheckpoint=0")
        insert = "INSERT INTO products(name, name_key, demo) VALUES (?, ?, 0)"
        writer.execute(insert, ("已提交", "已提交"))
        writer.commit()
        writer.execute(insert, ("未提交", "未提交"))
        assert (tmp_path / (DATABASE_NAME + "-wal")).stat().st_size > 0
        saved = backup(tmp_path)
        writer.rollback()
    assert list(saved.parent.iterdir()) == [saved]
    with closing(sqlite3.connect(saved)) as snapshot:
        assert snapshot.execute("SELECT name FROM products").fetchall() == [("已提交",)]


def test_upgrade_saves_old_schema_once_before_migrating(tmp_path):
    previous_schema(tmp_path)
    for _ in range(2):
        with library.workspace(tmp_path) as client:
            assert client.get(library.BASE).json()[0]["name"] == "旧产品"
    (saved,) = (tmp_path / "backups").iterdir()
    assert "pre-upgrade" in saved.name
    assert verify(saved) == "0010_planning"
    assert (
        verify(tmp_path / DATABASE_NAME)
        == ScriptDirectory.from_config(migration_config()).get_current_head()
    )
    restored = tmp_path / "older"
    restore(saved, restored)
    with library.workspace(restored) as client:
        assert client.get(library.BASE).json()[0]["name"] == "旧产品"


def test_backup_failure_stops_upgrade(tmp_path):
    previous_schema(tmp_path)
    (tmp_path / "backups").write_text("occupied")
    with pytest.raises(BackupError, match="停止升级"), library.workspace(tmp_path):
        pytest.fail("must not start")
    assert verify(tmp_path / DATABASE_NAME) == "0010_planning"


def test_failed_migration_rolls_back_and_preserves_backup(tmp_path):
    previous_schema(tmp_path)
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as connection:
        connection.execute("ALTER TABLE saved_plans ADD COLUMN brand JSON")
    with pytest.raises(OperationalError), library.workspace(tmp_path):
        pytest.fail("must not start")
    (saved,) = (tmp_path / "backups").iterdir()
    assert verify(saved) == verify(tmp_path / DATABASE_NAME) == "0010_planning"
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as connection:
        assert not connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='product_brands'"
        ).fetchone()


@pytest.mark.parametrize("damage", ["corrupt", "foreign", "unknown", "unversioned"])
def test_invalid_file_never_publishes_a_backup_or_restores(tmp_path, damage):
    previous_schema(tmp_path)
    source = tmp_path / DATABASE_NAME
    if damage == "corrupt":
        source.write_bytes(b"not a database")
    else:
        with closing(sqlite3.connect(source)) as conn:
            conn.execute("PRAGMA foreign_keys=OFF")
            if damage == "foreign":
                conn.execute("INSERT INTO documents VALUES (1, 999, 'a', 'a')")
            elif damage == "unknown":
                conn.execute("UPDATE alembic_version SET version_num = 'unknown'")
            else:
                conn.execute("DROP TABLE alembic_version")
            conn.commit()
    with pytest.raises((BackupError, sqlite3.Error)):
        backup(tmp_path)
    assert not list((tmp_path / "backups").iterdir())
    assert main(["restore", str(source), "--to", str(tmp_path / "failed")]) == 1
    assert not (tmp_path / "failed").exists()
    if damage != "corrupt":
        with pytest.raises(BackupError), library.workspace(tmp_path):
            pytest.fail("must not migrate")


@pytest.mark.parametrize(
    "damage",
    ["DROP TABLE review_events", "ALTER TABLE review_events DROP COLUMN checked_images"],
)
def test_incomplete_schema_fails_even_when_sqlite_integrity_is_ok(tmp_path, damage):
    with library.workspace(tmp_path):
        pass
    source = tmp_path / DATABASE_NAME
    with closing(sqlite3.connect(source)) as conn:
        conn.execute(damage)
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    with pytest.raises(BackupError, match="review_events"):
        verify(source)
    with pytest.raises(BackupError, match="review_events"):
        restore(source, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()
    with pytest.raises(ValueError, match="review_events"), library.workspace(tmp_path):
        pytest.fail("an incomplete workspace must not start")


def test_cli_uses_explicit_directory_and_refuses_overwrite(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MARKETFLOW_DATA_DIR", str(tmp_path / "unused"))
    folder = tmp_path / "explicit"
    assert main(["backup", "--data-dir", str(folder)]) == 1
    assert not folder.exists()
    with library.workspace(folder):
        pass
    assert main(["backup", "--data-dir", str(folder)]) == 0
    (snapshot,) = (folder / "backups").iterdir()
    assert main(["verify", str(snapshot)]) == 0
    command_line = ["restore", str(snapshot), "--to", str(tmp_path / "new")]
    assert main(command_line) == 0
    assert main(command_line) == 1
    assert "已存在" in capsys.readouterr().err
    assert not (tmp_path / "unused").exists()
