"""Real SQLite, HTTP and calendar integration using fictional observations."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from test_library import BASE, product, workspace
from test_library import client as client

from app import db
from app.backup import verify
from app.schema import migration_config

URL = BASE + "/1/intelligence"
OTHER = BASE + "/2/intelligence"
CALENDAR = BASE + "/1/calendar"
SIGNAL = {
    "title": "自习室离线记录",
    "summary": "访谈提到自习室信号不稳定。\n仍需确认具体需求。",
    "category": "用户需求",
    "source": "虚构访谈 · A 组",
    "observed_on": "2025-01-02",
}
BRIEF = {"signal_ids": [1], "audience": "在校生", "channel": "小红书", "kind": "短帖"}
SLOT = {"version": 1, "planned_at": "2030-01-01T13:20"}


def seed(c):
    product(c, "松页笔记")
    product(c, "示例商店")
    assert c.post(URL + "/signals", json=SIGNAL).status_code == 201
    made = c.post(URL + "/template", json=BRIEF)
    assert made.status_code == 201, made.text
    return made.json()["ideas"][0]


def test_archive_does_not_erase_citations_or_make_drafts(tmp_path):
    with workspace(tmp_path) as c:
        seed(c)
        assert c.post(URL + "/template", json=BRIEF).status_code == 409
        assert c.post(URL + "/signals", json=SIGNAL).status_code == 409
        toggle = URL + "/signals/1/archive"
        assert c.post(toggle, json={"archived": True}).is_success
        assert c.post(URL + "/template", json=BRIEF).status_code == 409
    with workspace(tmp_path) as c:
        data = c.get(URL).json()
        assert data["provider"] is None
        assert data["signals"] == [SIGNAL | {"archived": True, "id": 1}]
        assert len(data["ideas"]) == 3 and all(x["signal_ids"] == [1] for x in data["ideas"])
        assert c.get(CALENDAR).json()["drafts"] == []
        assert c.get(CALENDAR).json()["plans"] == []
        assert c.post(toggle, json={"archived": False}).is_success
        assert c.post(URL + "/template", json=BRIEF | {"channel": "B站"}).is_success


def test_project_boundary_and_validation(client):
    item = seed(client)
    assert client.get(OTHER).json()["signals"] == []
    assert client.get(OTHER).json()["ideas"] == []
    assert client.post(OTHER + "/template", json=BRIEF).status_code == 404
    assert client.post(OTHER + "/signals/1/archive", json={"archived": True}).status_code == 404
    target = f"{OTHER}/ideas/{item['id']}"
    assert client.post(target + "/schedule", json=SLOT).status_code == 404
    assert client.post(target + "/state", json={"state": "saved", "version": 1}).status_code == 404
    for invalid in [
        {"source": " "},
        {"summary": " "},
        {"summary": "密码=fictional"},
        {"title": "a\n标题"},
        {"observed_on": "2025-02-29"},
        {"observed_on": "2099-01-01"},
        {"category": "未知"},
        {"project_id": 2},
    ]:
        result = client.post(URL + "/signals", json=SIGNAL | invalid)
        assert result.status_code == 422 and "fictional" not in result.text
    for ids in ([], [1, 1], [True], [1, 2, 3, 4, 5, 6]):
        assert client.post(URL + "/template", json=BRIEF | {"signal_ids": ids}).status_code == 422
    assert (
        client.post(URL + "/template", json=BRIEF, headers={"X-MarketFlow": ""}).status_code == 403
    )


def test_human_choice_calendar_conflicts_and_rescheduling(client):
    idea = seed(client)
    root = f"{URL}/ideas/{idea['id']}"
    change = root + "/state"
    schedule = root + "/schedule"
    assert client.post(change, json={"version": 1, "state": "dismissed"}).is_success
    assert client.post(change, json={"version": 1, "state": "saved"}).status_code == 409
    assert client.post(schedule, json=SLOT | {"version": 2}).status_code == 409
    assert client.post(change, json={"version": 2, "state": "candidate"}).is_success
    result = client.post(schedule, json=SLOT | {"version": 3})
    current = result.json()["ideas"][0]
    assert current["state"] == "saved" and current["version"] == 4
    assert current["plan_version"] == 1 and current["planned_at"] == SLOT["planned_at"]
    assert client.post(schedule, json=SLOT | {"version": 4}).status_code == 409
    assert client.post(change, json={"version": 4, "state": "dismissed"}).status_code == 409
    (plan,) = client.get(CALENDAR).json()["plans"]
    assert plan["id"] == current["plan_id"] and plan["run_id"] is None
    assert idea["angle"] in plan["note"] and plan["topic"] == idea["topic"]
    url = f"{CALENDAR}/{plan['id']}"
    moved = SLOT | {
        "planned_at": "2030-02-01T08:00",
        "note": "",
        "target": {key: idea[key] for key in ("topic", "channel", "kind")},
    }
    assert client.put(url, json=moved).is_success
    updated = client.get(URL).json()["ideas"][0]
    assert updated["planned_at"] == moved["planned_at"] and updated["plan_version"] == 2
    assert client.post(url + "/cancel", json={"version": 2, "confirmed": True}).is_success
    assert client.get(URL).json()["ideas"][0]["plan_id"] is None
    assert client.post(schedule, json=SLOT | {"version": 4}).is_success
    assert len(client.get(CALENDAR).json()["plans"]) == 1


def test_existing_calendar_entry_rejects_entire_decision(client):
    idea = seed(client)
    target = {key: idea[key] for key in ("topic", "channel", "kind")}
    assert client.post(
        CALENDAR, json={"planned_at": SLOT["planned_at"], "note": "", "target": target}
    ).is_success
    action = f"{URL}/ideas/{idea['id']}/schedule"
    assert client.post(action, json=SLOT).status_code == 409
    assert client.get(URL).json()["ideas"][0] == idea


def test_only_one_simultaneous_schedule_succeeds(client):
    idea = seed(client)
    action = f"{URL}/ideas/{idea['id']}/schedule"
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(action, json=SLOT), range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(client.get(CALENDAR).json()["plans"]) == 1


def test_upgrade_from_previous_release_and_guarded_downgrade(tmp_path):
    engine = db.connect(tmp_path)
    config = migration_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0018_projects")
        connection.exec_driver_sql("INSERT INTO products(name,name_key,demo) VALUES ('甲','甲',0)")
        connection.commit()
    engine.dispose()
    with workspace(tmp_path) as c:
        assert c.get(BASE).json()[0]["name"] == "甲"
        assert c.get(URL).json()["signals"] == []
        assert c.post(URL + "/signals", json=SIGNAL).is_success
        (snapshot,) = (tmp_path / "backups").iterdir()
        assert verify(snapshot) == "0018_projects"
        with c.app.state.engine.connect() as conn:
            config.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="停止回退"):
                command.downgrade(config, "0018_projects")
        assert c.get(URL).json()["signals"][0]["title"] == SIGNAL["title"]
