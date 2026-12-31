"""Daily scope, local archives, adoption and safe upgrades without model access."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest
from alembic import command
from test_intelligence import CALENDAR, OTHER, SIGNAL, SLOT, URL
from test_library import client as client
from test_library import product, workspace

from app import db
from app.backup import backup, restore, verify
from app.briefings import rollover, service
from app.feeds import service as feeds
from app.feeds import transport
from app.providers import client as provider
from app.schema import migration_config
from app.writing.service import timestamp

BASE = URL + "/briefings"
DAY = SIGNAL["observed_on"]
PROFILE = "/api/products/1/profile"


def observe(c, **fields):
    assert c.post(URL + "/signals", json=SIGNAL | fields).is_success


def daily(c, day=DAY, base=BASE):
    response = c.get(base, params={"day": day})
    assert response.is_success, response.text
    return response.json()


def inputs(c):
    return {"day": DAY, "fingerprint": daily(c)["local"]["fingerprint"]}


def save(c):
    response = c.post(BASE + "/save", json=inputs(c))
    assert response.is_success, response.text
    return response.json()


def test_empty_date_bounds_daily_scope_and_selected_limit(client):
    product(client, "甲")
    product(client, "乙")
    assert client.get(BASE).json()["today"] == timestamp()[:10]
    assert daily(client)["local"] is None
    for day in ["", "20250102", "2025-1-02", "1999-12-31", "2025-02-29", "2099-12-31"]:
        assert client.get(BASE, params={"day": day}).status_code == 422
    assert client.get("/api/products/999/intelligence/briefings").status_code == 404
    for i in range(7):
        observe(client, title=f"课堂反馈 {i}")
    observe(client, title="昨天的更新", category="产品更新", observed_on="2025-01-01")
    result = daily(client)
    assert not result["provider"] and not result["history"]
    assert result["counts"] == {"用户需求": 7, "行业动态": 0, "产品更新": 0, "竞品观察": 0}
    assert len(result["local"]["signals"]) == 5
    assert daily(client, "2025-01-01")["counts"]["产品更新"] == 1
    assert daily(client, base=OTHER + "/briefings")["local"] is None
    assert client.post(OTHER + "/briefings/save", json=inputs(client)).status_code == 409
    assert client.post(BASE + "/preview", json=inputs(client)).status_code == 403
    assert not client.get(URL).json()["ideas"]


def test_rss_count_by_collection_not_publication_and_only_accepted_content(client, monkeypatch):
    product(client)
    path = URL + "/feeds"
    feed = dict(
        name="校报",
        url="https://updates.example.org/rss",
        category="行业动态",
        interval_hours=0,
        confirmed=True,
    )
    assert client.post(path, json=feed).is_success
    xml = (
        b"<rss><channel><item><title>A</title><pubDate>2024-10-01</pubDate></item></channel></rss>"
    )
    monkeypatch.setattr(transport, "fetch", lambda *_: transport.Downloaded(xml, None, None))
    monkeypatch.setattr(feeds, "now", lambda: DAY + "T23:59:59")
    assert client.post(path + "/1/sync", json={"version": 1}).is_success
    day = daily(client)
    assert day["pending"] == day["collected"] == 1 and not day["local"]
    assert daily(client, "2025-01-03")["collected"] == 0
    assert daily(client, "2024-10-01")["collected"] == 0
    assert client.post(
        path + "/items/1/state", json={"state": "saved", "category": "行业动态"}
    ).is_success
    day = daily(client)
    assert day["pending"] == 0 and day["counts"]["行业动态"] == 1
    saved = save(client)
    assert client.post(path + "/1/delete", json={"version": 1, "confirmed": True}).is_success
    assert daily(client)["collected"] == 0
    assert daily(client)["history"] == [saved]


def test_saved_versions_keep_frozen_focus_and_archived_evidence(tmp_path):
    with workspace(tmp_path) as c:
        product(c)
        observe(c)
        before = inputs(c)
        profile = c.get(PROFILE).json()
        updated = profile | {
            "goal": "解决自习室断网问题",
            "audience": "新生",
            "channels": ["微信公众号"],
        }
        assert c.put(PROFILE, json=updated).is_success
        assert c.post(BASE + "/save", json=before).status_code == 409
        first = save(c)
        assert first == save(c)
        assert first["focus"]["kind"] == "短文" and first["focus"]["audience"] == "新生"
        assert c.put(PROFILE, json=c.get(PROFILE).json() | {"goal": "另一个目标"}).is_success
        second = save(c)
        assert second["id"] != first["id"]
        assert daily(c)["history"] == [second, first]
        assert c.post(URL + "/signals/1/archive", json={"archived": True}).is_success
    with workspace(tmp_path) as c:
        desk = daily(c)
        assert not desk["local"] and len(desk["history"]) == 2
        old = desk["history"][1]
        assert old["focus"] == first["focus"] and old["content"] == first["content"]
        assert old["signals"][0]["archived"]
        assert (
            c.post(BASE + "/adopt", json={"report_id": first["id"], "index": 0}).status_code == 409
        )
        assert not c.get(URL).json()["ideas"]


def test_adoption_atomic_across_windows_and_later_versions(client):
    product(client)
    product(client, "示例店")
    observe(client)
    saved = save(client)
    choose = {"report_id": saved["id"], "index": 0}
    assert client.post(OTHER + "/briefings/adopt", json=choose).status_code == 404
    assert client.post(BASE + "/adopt", json=choose | {"index": 1}).status_code == 404
    assert client.post(BASE + "/adopt", json=choose | {"topic": "篡改"}).status_code == 422
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(BASE + "/adopt", json=choose), range(2)))
    assert all(r.is_success and r.json()["idea_ids"] == [1] for r in results)
    (idea,) = client.get(URL).json()["ideas"]
    assert idea["state"] == "candidate" and idea["signal_ids"] == [1]
    assert client.get(CALENDAR).json()["drafts"] == []
    assert client.post(URL + "/ideas/1/schedule", json=SLOT).is_success
    observe(client, title="无关消息", category="行业动态")
    latest = save(client)
    assert latest["id"] != saved["id"]
    link = client.post(BASE + "/adopt", json=choose | {"report_id": latest["id"]})
    assert link.json()["idea_ids"][0] == 1
    (stored,) = client.get(URL).json()["ideas"]
    assert stored["state"] == "saved" and stored["plan_id"]
    assert daily(client)["local"]["idea_ids"][0] == 1


def archive(c):
    state = c.app.state
    return rollover.archive_yesterday(
        state.engine, state.writes, state.briefing_locks, state.journal, Event(), "2025-01-03"
    )


def test_once_daily_rollover_never_calls_model_or_writes_during_restore(client, monkeypatch):
    product(client)
    product(client, "乙")
    observe(client)
    model = Mock(side_effect=AssertionError("unexpected"))
    monkeypatch.setattr(provider, "complete", model)
    state = client.app.state
    assert state.writes.enter(True) is None
    try:
        assert not archive(client)
    finally:
        state.writes.leave()
    with state.briefing_locks.reserve(1, DAY):
        assert not archive(client)
    assert not daily(client)["history"]
    assert archive(client) and archive(client)
    (saved,) = daily(client)["history"]
    assert saved["automatic"] and saved["model"] == "mock" and saved == save(client)
    assert not daily(client, base=OTHER + "/briefings")["history"]
    assert not state.writes.writers
    model.assert_not_called()


def test_rollover_on_restart_and_history_in_backup(tmp_path, monkeypatch):
    with workspace(tmp_path) as c:
        product(c)
        observe(c)
    original = rollover.archive_yesterday
    ready = Event()

    def run(*args):
        result = original(*args)
        ready.set()
        return result

    monkeypatch.setattr(rollover, "timestamp", lambda: "2025-01-03T08:00:00+08:00")
    monkeypatch.setattr(rollover, "archive_yesterday", run)
    with workspace(tmp_path) as c:
        assert ready.wait(5)
        (saved,) = daily(c)["history"]
        assert saved["automatic"]
        copied = tmp_path / "copy"
        restore(backup(tmp_path), copied)
    with workspace(copied) as c:
        assert daily(c)["history"] == [saved]


def test_limit_never_evicts_history(client, monkeypatch):
    product(client)
    observe(client)
    monkeypatch.setattr(service, "LIMIT", 1)
    saved = save(client)
    assert save(client) == saved
    observe(client, title="新的观察")
    assert client.post(BASE + "/save", json=inputs(client)).status_code == 409
    assert archive(client)
    assert daily(client)["history"] == [saved]


def test_upgrade_preserves_existing_charges_and_refuses_loss(tmp_path):
    engine = db.connect(tmp_path)
    config = migration_config()
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0020_feeds")
        conn.exec_driver_sql("INSERT INTO products(name,name_key,demo) VALUES ('甲','甲',0)")
        conn.exec_driver_sql(
            "INSERT INTO intelligence_charges(product_id,created_at,model,input_tokens,output_tokens,cost_micro) "
            "VALUES(1,?,'test',1,2,303)",
            (timestamp(),),
        )
        conn.commit()
    engine.dispose()
    with workspace(tmp_path) as c:
        (prior,) = (tmp_path / "backups").iterdir()
        assert verify(prior) == "0020_feeds"
        assert c.get("/api/products/1/dashboard").json()["operations"]["costs"] == [
            {"kind": "intelligence", "held_micro": 0, "estimated_micro": 303}
        ]
        observe(c)
        report = save(c)
        with c.app.state.engine.connect() as conn:
            config.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="停止回退"):
                command.downgrade(config, "0020_feeds")
        assert daily(c)["history"] == [report]
