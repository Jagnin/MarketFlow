"""Exercise the journal on disposable storage, including real SQLite lock contention."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from test_library import workspace

from app.events import store
from app.events.store import running_journal

JOURNAL = "logs/events.sqlite3"
SECRET = "private-example-not-for-diagnostics"


def test_retention_limits_are_applied_in_memory_and_on_disk(tmp_path, monkeypatch):
    assert store.MAX_EVENTS == 1000
    assert store.MAX_AGE == 30 * 86400
    monkeypatch.setattr(store, "MAX_EVENTS", 3)
    now = 1_800_000_000
    monkeypatch.setattr(store, "time", lambda: now)
    with running_journal(tmp_path) as journal:
        for job in range(1, 5):
            journal.emit("jobs", "job_started", job_id=job)
        assert [e.job_id for e in journal.recent()[0]] == [4, 3, 2]
        with closing(sqlite3.connect(tmp_path / JOURNAL)) as db:
            rows = db.execute("SELECT job_id FROM events ORDER BY rowid DESC").fetchall()
            assert rows == [(4,), (3,), (2,)]
        now += store.MAX_AGE + 1
        assert journal.recent()[0] == []
        journal.emit("jobs", "job_started", job_id=5)
    with closing(sqlite3.connect(tmp_path / JOURNAL)) as db:
        assert db.execute("SELECT job_id FROM events").fetchall() == [(5,)]
    # The service could be offline for longer than the entire retention window.
    now += store.MAX_AGE + 1
    with running_journal(tmp_path) as restarted:
        assert restarted.recent() == ([], "disk")
    with closing(sqlite3.connect(tmp_path / JOURNAL)) as db:
        assert db.execute("SELECT count(*) FROM events").fetchone() == (0,)


def test_concurrent_workers_keep_the_same_records_and_order_after_restart(tmp_path):
    with running_journal(tmp_path) as journal:

        def write(job):
            journal.emit("jobs", "job_completed", job_id=job)

        with ThreadPoolExecutor(max_workers=6) as workers:
            list(workers.map(write, range(1, 33)))
        saved, storage = journal.recent()
        assert storage == "disk"
        assert sorted(e.job_id for e in saved) == list(range(1, 33))
        assert len({e.id for e in saved}) == 32
    with running_journal(tmp_path) as restarted:
        assert restarted.recent() == (saved, "disk")


def test_invalid_location_keeps_existing_file_and_bounded_memory_events(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "MAX_EVENTS", 3)
    conflict = tmp_path / "logs"
    conflict.write_bytes(SECRET.encode())
    with running_journal(tmp_path) as journal:
        rows, storage = journal.recent()
        assert storage == "memory" and rows[0].code == "storage_unavailable"
        for job in range(1, 5):
            journal.emit("jobs", "job_started", job_id=job)
        assert [e.job_id for e in journal.recent()[0]] == [4, 3, 2]
    assert conflict.read_bytes() == SECRET.encode()


def test_journal_lock_cannot_undo_or_mask_a_successful_save(tmp_path):
    settings = "/api/settings"
    with workspace(tmp_path) as client:
        original = client.get(settings).json()
        choice = {**original["effective"], "daily_limit": 0}
        with closing(sqlite3.connect(tmp_path / JOURNAL)) as locked:
            locked.execute("BEGIN EXCLUSIVE")
            response = client.post(
                settings, json={"version": original["version"], "preferences": choice}
            )
            assert response.status_code == 200
            entries = client.get(settings + "/logs").json()
            assert entries["storage"] == "memory"
            assert {e["code"] for e in entries["items"]} >= {
                "settings_saved",
                "storage_unavailable",
            }
        assert client.get("/api/health").status_code == 200
    with workspace(tmp_path) as restarted:
        state = restarted.get(settings).json()
        assert state["customized"] and state["effective"] == choice
        assert restarted.get(settings + "/logs").json()["storage"] == "disk"


def test_unrecognized_metadata_is_rejected_on_both_write_and_reopen(tmp_path):
    with running_journal(tmp_path) as journal:
        journal.emit("system", SECRET)
        journal.emit(SECRET, "service_started")
        journal.emit("system", "service_started", trace_id=SECRET)
        journal.emit("system", "service_started", status=SECRET)
        assert journal.recent() == ([], "disk")
        journal.emit("system", "service_started")
    assert SECRET.encode() not in (tmp_path / JOURNAL).read_bytes()
    with closing(sqlite3.connect(tmp_path / JOURNAL)) as db, db:
        db.execute("UPDATE events SET code = ?", (SECRET,))
    with running_journal(tmp_path) as restarted:
        rows, storage = restarted.recent()
        assert storage == "memory" and rows[0].code == "storage_unavailable"
        assert SECRET not in str([e.public() for e in rows])


def test_startup_failure_records_only_a_fixed_code_and_preserves_original_error(tmp_path):
    with pytest.raises(RuntimeError, match=SECRET), running_journal(tmp_path):
        raise RuntimeError(SECRET)
    with running_journal(tmp_path) as restarted:
        assert [e.code for e in restarted.recent()[0]] == ["startup_failed"]
    assert SECRET.encode() not in (tmp_path / JOURNAL).read_bytes()
