"""Clock-controlled polling, restore and migration tests on temporary workspaces."""

from threading import Event
from unittest.mock import Mock

import pytest
from alembic import command
from test_feeds import FEEDS, SOURCE, article, create, rss
from test_library import product, workspace
from test_recovery import URL, selection

from app import db
from app.backup import backup, restore, verify
from app.feeds import collector, schedule, service, transport
from app.schema import migration_config


@pytest.fixture
def clock(monkeypatch):
    # Invoke the actual poll cycle deterministically in tests, without a racing thread.
    instant = ["2026-01-01T08:00:00"]
    monkeypatch.setattr(service, "now", lambda: instant[0])
    download = Mock(return_value=rss(article()))
    monkeypatch.setattr(transport, "fetch", download)
    return instant, download


def run_tick(c):
    state = c.app.state
    schedule.tick(state.feeds, state.writes, state.journal, Event())


def test_one_interval_across_clients_skip_missed_and_respect_restore(tmp_path, clock):
    instant, download = clock
    with workspace(tmp_path) as c, workspace(tmp_path) as other:
        product(c)
        assert c.app.state.feeds is other.app.state.feeds
        create(c, interval_hours=1)
        create(c, url="https://manual.example.org/", interval_hours=0)
        run_tick(c)
        download.assert_not_called()
        instant[0] = "2026-01-04T08:00:00"
        gate = c.app.state.writes
        assert gate.enter(True) is None
        run_tick(other)
        gate.leave()
        download.assert_not_called()
        run_tick(c)
        run_tick(other)
        download.assert_called_once_with(SOURCE["url"], None, None)
        report = c.get(FEEDS).json()
        assert report["total"] == 1
        assert report["feeds"][1]["next_at"] == "2026-01-04T09:00:00"
        assert report["feeds"][0]["next_at"] is None
        assert not gate.writers
        queued = selection(c)
        assert c.post(URL + "/restore", json=queued).is_success
        instant[0] = "2026-01-05T08:00:00"
        run_tick(c)
        download.assert_called_once()
    with workspace(tmp_path) as c:
        assert c.get(URL + "/status").json()["result"]["success"]
        manual, restored = c.get(FEEDS).json()["feeds"]
        assert restored["paused"] and restored["next_at"] is None
        assert not manual["paused"] and manual["next_at"] is None
        run_tick(c)
        download.assert_called_once()


def test_due_at_startup_is_collected_without_opening_the_page(tmp_path, clock):
    instant, download = clock
    started = Event()

    def respond(*args):
        started.set()
        return rss(article())

    download.side_effect = respond
    with workspace(tmp_path) as c:
        product(c)
        create(c, interval_hours=12)
    instant[0] = "2026-01-01T20:00:00"
    with workspace(tmp_path):
        assert started.wait(5)
    with workspace(tmp_path) as c:
        assert c.get(FEEDS).json()["total"] == 1
        download.assert_called_once()


def test_offline_restore_also_pauses_network_without_modifying_the_original(tmp_path, clock):
    instant, download = clock
    with workspace(tmp_path) as c:
        product(c)
        create(c, interval_hours=1)
        snapshot = backup(tmp_path)
        restored = tmp_path / "restored"
        restore(snapshot, restored)
        assert c.get(FEEDS).json()["feeds"][0]["paused"] is False
    instant[0] = "2026-01-03T08:00:00"
    with workspace(restored) as c:
        run_tick(c)
        assert c.get(FEEDS).json()["feeds"][0]["paused"] is True
        download.assert_not_called()


def test_failure_isolated_and_never_completes_an_ai_call(tmp_path, clock):
    instant, download = clock
    download.side_effect = [transport.FeedError("订阅源响应超时。"), rss(article())]
    with workspace(tmp_path) as c:
        product(c)
        create(c, interval_hours=1)
        create(c, interval_hours=1, url="https://weekly.example.org/atom")
        instant[0] = "2026-01-01T09:00:00"
        run_tick(c)
        run_tick(c)
        data = c.get(FEEDS).json()
        second, first = data["feeds"]
        assert first["last_error"] and not first["last_success_at"]
        assert second["last_success_at"] and data["total"] == 1
        assert first["next_at"] == second["next_at"] == "2026-01-01T10:00:00"
        assert download.call_count == 2
        assert not c.app.state.writes.writers
        assert c.get(FEEDS.removesuffix("/feeds")).json()["signals"] == []


def test_failed_write_does_not_repeat_the_download_each_poll(tmp_path, clock, monkeypatch):
    instant, download = clock
    with workspace(tmp_path) as c:
        product(c)
        create(c, interval_hours=1)
        instant[0] = "2026-01-01T09:00:00"
        monkeypatch.setattr(collector, "_store", Mock(side_effect=OSError("test")))
        run_tick(c)
        run_tick(c)
        download.assert_called_once()
        report = c.get(FEEDS).json()
        assert report["total"] == 0 and report["feeds"][0]["next_at"] == "2026-01-01T10:00:00"
        assert not c.app.state.feeds.active() and not c.app.state.writes.writers


def test_pre_upgrade_backup_and_guarded_downgrade(tmp_path):
    engine = db.connect(tmp_path)
    config = migration_config()
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0019_intelligence")
        conn.exec_driver_sql("INSERT INTO products(name,name_key,demo) VALUES ('甲','甲',0)")
        conn.commit()
    engine.dispose()
    with workspace(tmp_path) as c:
        (old,) = (tmp_path / "backups").iterdir()
        assert verify(old) == "0019_intelligence"
        assert not c.get(FEEDS).json()["feeds"]
        create(c)
        with c.app.state.engine.connect() as conn:
            config.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="回退"):
                command.downgrade(config, "0019_intelligence")
        assert c.get(FEEDS).json()["feeds"][0]["url"] == SOURCE["url"]
