"""Exercise the daily backup clock without changing the system time or live data."""

from datetime import UTC, datetime, timedelta
from threading import Event
from unittest.mock import Mock

import pytest

from app import db
from app.backup import backup, verify
from app.system import backup_files as files
from app.system import schedule

START = datetime(2026, 12, 31, 11, 59, tzinfo=UTC)  # 19:59 Beijing


@pytest.fixture
def clock(tmp_path, monkeypatch):
    engine = db.connect(tmp_path)
    try:
        db.migrate(engine)
    finally:
        engine.dispose()
    now = Mock(return_value=START)
    monkeypatch.setattr(schedule, "_now", now)
    return now


def test_opt_in_beijing_hour_busy_skip_and_disable(tmp_path, clock):
    journal = Mock()
    schedule._tick(tmp_path, journal)
    assert schedule.status(tmp_path) == dict(
        enabled=False, hour=20, keep=7, last_success=None, last_error=None, next_due=None
    )
    assert not (tmp_path / schedule._FILE).exists()
    schedule.configure(tmp_path, enabled=True, hour=20, keep=2)
    assert schedule.status(tmp_path)["next_due"] == "2026-12-31T12:00:00+00:00"
    schedule._tick(tmp_path, journal)
    clock.return_value += timedelta(minutes=1)
    with files.busy:
        schedule._tick(tmp_path, journal)
    assert not files.directory(tmp_path).exists()
    schedule._tick(tmp_path, journal)
    journal.emit.assert_called_once_with("backup", "backup_created")
    (item,) = files.snapshots(tmp_path)
    assert item.kind == "auto" and verify(files.directory(tmp_path) / item.name)
    assert schedule.status(tmp_path)["last_success"] == "2026-12-31T12:00:00+00:00"
    assert schedule.status(tmp_path)["next_due"] == "2027-01-01T12:00:00+00:00"
    schedule.configure(tmp_path, enabled=True, hour=0, keep=2)
    assert schedule.status(tmp_path)["next_due"] == "2026-12-31T16:00:00+00:00"
    schedule.configure(tmp_path, enabled=False, hour=0, keep=2)
    clock.return_value += timedelta(days=5)
    schedule._tick(tmp_path, journal)
    assert schedule.status(tmp_path)["next_due"] is None
    assert files.snapshots(tmp_path) == [item]


def test_one_catch_up_on_startup_and_no_replay_after_restart(tmp_path, clock):
    schedule.configure(tmp_path, enabled=True, hour=20, keep=7)
    clock.return_value += timedelta(days=8, hours=1)
    created = Event()
    journal = Mock()
    journal.emit.side_effect = lambda *_: created.set()
    with schedule.running_schedule(tmp_path, journal):
        assert created.wait(4)
    assert schedule.status(tmp_path)["next_due"] == "2027-01-09T12:00:00+00:00"
    schedule._tick(tmp_path, journal)
    assert len(files.snapshots(tmp_path)) == 1


def test_prunes_only_recognized_unprotected_auto_snapshots(tmp_path, clock):
    first = backup(tmp_path, kind="auto")
    old = backup(tmp_path, kind="auto")
    manual = backup(tmp_path)
    upgrade = backup(tmp_path, before_upgrade=True)
    safety = backup(tmp_path, kind="pre-restore")
    private = first.parent / "marketflow-auto-personal.sqlite3"
    private.touch()
    link = first.with_name("marketflow-auto-20260701T120000Z-123456789abc.sqlite3")
    link.hardlink_to(private)
    files.save_state(tmp_path, files.RESTORE_STATE, {"phase": "pending", "name": first.name})
    schedule.configure(tmp_path, enabled=True, hour=20, keep=1)
    assert old.exists()
    clock.return_value += timedelta(minutes=1)
    schedule._tick(tmp_path, Mock())
    assert not old.exists()
    assert all(path.exists() for path in [manual, upgrade, safety, first, private, link])
    assert len([s for s in files.snapshots(tmp_path) if s.kind == "auto"]) == 2


def test_failure_retries_once_without_pruning_or_exposing_errors(tmp_path, clock, monkeypatch):
    old = backup(tmp_path, kind="auto")
    schedule.configure(tmp_path, enabled=True, hour=20, keep=1)
    broken = Mock(side_effect=OSError("private path"))
    journal = Mock()
    with monkeypatch.context() as patch:
        patch.setattr(schedule, "backup", broken)
        clock.return_value += timedelta(minutes=1)
        schedule._tick(tmp_path, journal)
        status = schedule.status(tmp_path)
        assert status["last_error"] and "private" not in str(status)
        assert status["next_due"] == "2026-12-31T12:15:00+00:00"
        clock.return_value += timedelta(minutes=14)
        schedule._tick(tmp_path, journal)
        assert broken.call_count == 1
        clock.return_value += timedelta(minutes=1)
        schedule._tick(tmp_path, journal)
        assert schedule.status(tmp_path)["next_due"] == "2027-01-01T12:00:00+00:00"
        clock.return_value += timedelta(minutes=50)
        schedule._tick(tmp_path, journal)
        assert old.exists() and broken.call_count == 2
    clock.return_value += timedelta(days=1)
    schedule._tick(tmp_path, journal)
    assert not old.exists()
    assert schedule.status(tmp_path)["last_error"] is None


def test_cleanup_failure_preserves_verified_copy_and_scheduled_time(tmp_path, clock, monkeypatch):
    schedule.configure(tmp_path, enabled=True, hour=20, keep=1)
    prior = schedule.status(tmp_path)

    def interrupted(folder, saved, keep):
        assert schedule.status(folder) == prior
        assert verify(saved) and keep == 1
        raise PermissionError("private path")

    monkeypatch.setattr(schedule, "_prune", interrupted)
    clock.return_value += timedelta(minutes=1)
    schedule._tick(tmp_path, Mock())
    status = schedule.status(tmp_path)
    assert status["last_success"] == "2026-12-31T12:00:00+00:00"
    assert status["next_due"] == "2027-01-01T12:00:00+00:00"
    assert "清理" in status["last_error"] and "private" not in str(status)
    assert len(files.snapshots(tmp_path)) == 1


def test_invalid_settings_cannot_start_a_backup_or_leak_data(tmp_path, clock):
    schedule.configure(tmp_path, enabled=True, hour=20, keep=1)
    raw = files.load_state(tmp_path, schedule._FILE)
    for values in [
        {"keep": False},
        {"hour": 24},
        {"enabled": 1},
        {"next_due": -1},
        {"problem": "private path"},
        {"last_success": "private"},
    ]:
        files.save_state(tmp_path, schedule._FILE, raw | values)
        status = schedule.status(tmp_path)
        assert not status["enabled"] and status["last_error"] and "private" not in str(status)
    (tmp_path / schedule._FILE).write_bytes(b"invalid")
    clock.return_value += timedelta(days=1)
    schedule._tick(tmp_path, Mock())
    assert not files.directory(tmp_path).exists()
    assert schedule.status(tmp_path)["last_error"]
    schedule.configure(tmp_path, enabled=True, hour=20, keep=1)
    assert schedule.status(tmp_path)["last_error"] is None
