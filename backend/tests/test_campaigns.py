"""Campaigns, local spending and calendar links in disposable SQLite workspaces."""

import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import test_covers as sample
import test_intelligence as intel
import test_publishing as publishing
from test_event_log import events, trace
from test_library import BASE, product, workspace
from test_library import client as client

PATH = BASE + "/1/campaigns"
OTHER = BASE + "/2/campaigns"
FIRST = PATH + "/1"
SECOND = PATH + "/2"
BRIEF = {
    "name": "松页读书周",
    "goal": "介绍离线记录功能",
    "audience": "校园读书会成员",
    "start_on": "2024-02-29",
    "end_on": "2024-03-06",
    "channels": ["小红书", "B站"],
    "budget_fen": 3500,
    "target_posts": 3,
    "target_views": 1000,
    "signal_ids": [],
}
EXPENSE = {"version": 1, "spent_on": "2024-02-29", "amount_fen": 17, "note": "海报纸"}
TOPIC = {"topic": "如何做阅读笔记", "channel": "B站", "kind": "短文"}
PLAN = {"planned_at": "2024-03-06T23:59", "target": TOPIC, "note": "核对书名"}
SLOT = PLAN | {"version": 1}
LINK = {"version": 1, "plan_id": 1, "plan_version": 1}


def desk(response):
    assert response.is_success, response.text
    trace(response)
    data = response.json()
    assert set(data) == {"campaigns", "signals", "ideas", "plans", "drafts", "records", "now"}
    datetime.strptime(data["now"], "%Y-%m-%dT%H:%M")
    return data


def latest(response):
    return desk(response)["campaigns"][0]


def create(c, **fields):
    response = c.post(PATH, json=BRIEF | fields)
    assert response.status_code == 201, response.text
    return latest(response)


def test_campaign_lifecycle_citations_and_persistence(tmp_path):
    with workspace(tmp_path) as c:
        intel.seed(c)
        initial = desk(c.get(PATH))
        assert not initial["campaigns"] and initial["signals"][0]["title"] == intel.SIGNAL["title"]
        row = create(c, signal_ids=[1])
        assert row["state"] == "draft" and not row["archived"] and row["version"] == 1
        assert row["signal_ids"] == [1] and not row["progress"]["items"]
        assert c.post(PATH, json=BRIEF | {"name": "  松页读书周 "}).status_code == 409
        assert c.post(intel.URL + "/signals/1/archive", json={"archived": True}).is_success
        stored = desk(c.get(PATH))
        assert stored["campaigns"][0]["signal_ids"] == [1] and stored["signals"][0]["archived"]
        separate = BRIEF | {"name": "另一场活动", "signal_ids": [1]}
        assert c.post(PATH, json=separate).status_code == 409
        for version, state in enumerate(("active", "paused"), start=1):
            body = {"state": state, "version": version}
            assert latest(c.post(FIRST + "/state", json=body))["state"] == state
            assert c.post(FIRST + "/state", json=body).status_code == 409
        edit = BRIEF | {
            "name": "读书周·春季",
            "version": 3,
            "channels": ["通用"],
            "target_views": None,
        }
        changed = latest(c.post(FIRST + "/edit", json=edit))
        assert changed["name"] == edit["name"] and changed["target_views"] is None
        assert changed["channels"] == ["通用"] and not changed["signal_ids"]
        assert c.post(FIRST + "/edit", json=edit).status_code == 409
        latest(c.post(FIRST + "/state", json={"version": 4, "state": "completed"}))
        assert c.post(FIRST + "/edit", json=edit | {"version": 5}).status_code == 409
        archive = {"version": 5, "archived": True, "confirmed": True}
        assert c.post(FIRST + "/archive", json=archive | {"confirmed": False}).status_code == 422
        assert latest(c.post(FIRST + "/archive", json=archive))["archived"]
        reopen = {"version": 6, "state": "active"}
        assert c.post(FIRST + "/state", json=reopen).status_code == 409
    with workspace(tmp_path) as c:
        assert latest(c.get(PATH))["archived"]
        restore = {"version": 6, "archived": False, "confirmed": True}
        row = latest(c.post(FIRST + "/archive", json=restore))
        assert row["state"] == "completed" and not row["archived"]
        assert latest(c.post(FIRST + "/state", json=reopen | {"version": 7}))["state"] == "active"


def test_strict_brief_validation_and_local_header(client):
    product(client)
    for invalid in [
        {"name": " "},
        {"name": "甲" * 61},
        {"goal": "甲" * 161},
        {"audience": "甲" * 61},
        *({key: "密码=fictional"} for key in ("name", "goal", "audience")),
        {"start_on": "2023-02-29"},
        {"start_on": "1999-12-31"},
        {"end_on": "2100-01-01"},
        {"end_on": "2024-3-01"},
        {"end_on": "2024-02-28"},
        {"channels": []},
        {"channels": ["未知"]},
        {"channels": ["B站", "B站"]},
        *({"budget_fen": value} for value in (-1, True, 1.5, "50", 1_000_000_000)),
        {"target_posts": 0},
        {"target_posts": 10_001},
        {"target_views": 0},
        {"target_views": 1_000_000_001},
        {"signal_ids": [1, 1]},
        {"signal_ids": list(range(1, 12))},
        {"state": "active"},
        {"publish": True},
    ]:
        result = client.post(PATH, json=BRIEF | invalid)
        assert result.status_code == 422 and "fictional" not in result.text, invalid
        if invalid.get("goal") == "密码=fictional":
            (entry,) = events(client, q=trace(result))["items"]
            assert "fictional" not in str(entry) and BRIEF["name"] not in str(entry)
    assert client.post(PATH, json=BRIEF, headers={"X-MarketFlow": ""}).status_code == 403
    assert not desk(client.get(PATH))["campaigns"]
    create(client, budget_fen=0, end_on=BRIEF["start_on"])


def test_campaign_links_and_expenses_are_scoped_to_one_product(client):
    idea = intel.seed(client)
    create(client, signal_ids=[1])
    assert client.post(FIRST + "/expenses", json=EXPENSE).is_success
    assert client.post(intel.CALENDAR, json=PLAN).is_success
    assert client.get(BASE + "/99/campaigns").status_code == 404
    assert client.post(OTHER, json=BRIEF | {"signal_ids": [1]}).status_code == 404
    assert client.post(OTHER + "/1/edit", json=BRIEF | {"version": 2}).status_code == 404
    second = latest(client.post(OTHER, json=BRIEF))
    root = f"{OTHER}/{second['id']}"
    target = {"idea_id": idea["id"], "idea_version": idea["version"]}
    for op, payload in [
        ("schedule", SLOT | {"target": target}),
        ("link", LINK),
        ("expenses/1/void", {"version": 1, "confirmed": True}),
    ]:
        assert client.post(f"{root}/{op}", json=payload).status_code == 404
    data = desk(client.get(OTHER))
    assert data["campaigns"] == [second]
    assert not data["ideas"] and not data["signals"] and not data["plans"]
    assert latest(client.get(PATH))["spent_fen"] == 17


def test_expenses_use_integer_fen_and_keep_a_void_history(client):
    product(client)
    create(client, budget_fen=20)
    path = FIRST + "/expenses"
    for invalid in [
        *({"amount_fen": value} for value in (0, -1, 1.1, "15", False, 1_000_000_000)),
        {"note": " "},
        {"note": "甲" * 101},
        {"note": "密码=fictional"},
        {"spent_on": "2024-02-30"},
    ]:
        result = client.post(path, json=EXPENSE | invalid)
        assert result.status_code == 422 and "fictional" not in result.text
    for day in ("2024-02-28", "2024-03-07"):
        assert client.post(path, json=EXPENSE | {"spent_on": day}).status_code == 422
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(path, json=EXPENSE), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    row = latest(client.get(PATH))
    assert row["spent_fen"] == 17 and len(row["expenses"]) == 1
    shorter = BRIEF | {"start_on": "2024-03-01", "version": 2}
    assert client.post(FIRST + "/edit", json=shorter).status_code == 409
    extra = EXPENSE | {"version": 2, "spent_on": BRIEF["end_on"], "amount_fen": 12}
    assert latest(client.post(path, json=extra))["spent_fen"] == 29
    void = path + "/1/void"
    assert client.post(void, json={"version": 3, "confirmed": False}).status_code == 422
    assert client.post(void, json={"version": 2, "confirmed": True}).status_code == 409
    row = latest(client.post(void, json={"version": 3, "confirmed": True}))
    assert row["spent_fen"] == 12 and len(row["expenses"]) == 2
    assert {e["id"]: e["voided"] for e in row["expenses"]} == {1: True, 2: False}
    assert client.post(void, json={"version": 4, "confirmed": True}).status_code == 409
    assert client.post(FIRST + "/edit", json=shorter | {"version": 4}).is_success
    create(client, name="下期活动", start_on="2099-12-31", end_on="2099-12-31")
    future = EXPENSE | {"spent_on": "2099-12-31"}
    assert client.post(SECOND + "/expenses", json=future).status_code == 422
    assert latest(client.get(PATH))["spent_fen"] == 0


def test_schedule_rejects_mixed_targets_bad_dates_and_unselected_channels(client):
    product(client)
    row = create(client)
    schedule = FIRST + "/schedule"
    for invalid in [
        {"target": TOPIC | {"idea_id": 1, "idea_version": 1}},
        {"target": TOPIC | {"topic": "密码=fictional"}},
        {"planned_at": "2024-03-01T12:00Z"},
        {"note": "密码=fictional"},
        {"note": "甲" * 301},
    ]:
        result = client.post(schedule, json=SLOT | invalid)
        assert result.status_code == 422 and "fictional" not in result.text
    for invalid in [
        {"target": TOPIC | {"channel": "X"}},
        {"planned_at": "2024-02-28T23:59"},
        {"planned_at": "2024-03-07T00:00"},
    ]:
        assert client.post(schedule, json=SLOT | invalid).status_code == 422
    assert latest(client.get(PATH)) == row and not client.get(intel.CALENDAR).json()["plans"]
    (item,) = latest(client.post(schedule, json=SLOT))["progress"]["items"]
    assert item["topic"] == TOPIC["topic"] and not item["outside"]
    assert client.get(intel.CALENDAR).json()["plans"][0]["id"] == item["plan_id"]


def test_idea_schedule_is_atomic_and_follows_calendar_changes(client):
    idea = intel.seed(client)
    create(client, signal_ids=[1])
    target = {"idea_id": idea["id"], "idea_version": idea["version"]}
    schedule = FIRST + "/schedule"
    stale = SLOT | {"target": target | {"idea_version": 2}}
    assert client.post(schedule, json=stale).status_code == 409
    assert client.get(intel.URL).json()["ideas"][0] == idea
    data = desk(client.post(schedule, json=SLOT | {"target": target}))
    current = client.get(intel.URL).json()["ideas"][0]
    (plan,) = client.get(intel.CALENDAR).json()["plans"]
    assert not data["plans"] and idea["id"] not in {item["id"] for item in data["ideas"]}
    assert current["state"] == "saved" and current["plan_id"] == plan["id"]
    assert plan["topic"] == idea["topic"] and not data["drafts"]
    assert data["campaigns"][0]["progress"]["items"][0]["plan_id"] == plan["id"]
    url = f"{intel.CALENDAR}/{plan['id']}"
    moved = SLOT | {"planned_at": "2024-03-07T00:00", "target": {k: idea[k] for k in TOPIC}}
    assert client.put(url, json=moved).is_success
    (item,) = latest(client.get(PATH))["progress"]["items"]
    assert item["outside"] and item["planned_at"] == moved["planned_at"]
    assert client.post(url + "/cancel", json={"version": 2, "confirmed": True}).is_success
    assert not latest(client.get(PATH))["progress"]["items"]
    assert client.get(intel.URL).json()["ideas"][0]["plan_id"] is None


def test_failed_idea_schedule_cannot_save_an_idea_or_claim_a_duplicate_slot(client):
    idea = intel.seed(client)
    original = create(client)
    duplicate = PLAN | {"target": {key: idea[key] for key in TOPIC}}
    existing = client.post(intel.CALENDAR, json=duplicate).json()["plans"]
    target = {"idea_id": idea["id"], "idea_version": idea["version"]}
    assert client.post(FIRST + "/schedule", json=SLOT | {"target": target}).status_code == 409
    data = desk(client.get(PATH))
    assert data["campaigns"] == [original] and data["ideas"][0] == idea
    assert data["plans"] == existing


def test_existing_slots_must_also_match_channel_and_period(client):
    product(client)
    row = create(client)
    for plan_id, invalid in enumerate(
        [{"target": TOPIC | {"channel": "X"}}, {"planned_at": "2024-02-28T23:59"}], start=1
    ):
        assert client.post(intel.CALENDAR, json=PLAN | invalid).is_success
        result = client.post(FIRST + "/link", json=LINK | {"plan_id": plan_id})
        assert result.status_code == 422
    assert latest(client.get(PATH)) == row


def test_only_one_campaign_can_claim_a_plan_and_unlink_never_cancels(client):
    product(client)
    create(client)
    create(client, name="校园书单")
    assert client.post(intel.CALENDAR, json=PLAN).is_success
    assert client.post(FIRST + "/link", json=LINK | {"plan_version": 2}).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda path: client.post(path + "/link", json=LINK), [FIRST, SECOND])
        )
    assert sorted(r.status_code for r in results) == [200, 409]
    data = desk(client.get(PATH))
    assert [c["id"] for c in data["campaigns"]] == [2, 1]
    owner, other = sorted(data["campaigns"], key=lambda c: -len(c["progress"]["items"]))
    assert len(owner["progress"]["items"]) == 1 and not other["progress"]["items"]
    before = client.get(intel.CALENDAR).json()["plans"]
    unlink = f"{PATH}/{owner['id']}/unlink"
    body = LINK | {"version": owner["version"], "plan_version": before[0]["version"]}
    assert client.post(unlink, json=body).status_code == 422
    assert client.post(unlink, json=body | {"confirmed": False}).status_code == 422
    stale = body | {"confirmed": True, "plan_version": body["plan_version"] + 1}
    assert client.post(unlink, json=stale).status_code == 409
    assert client.post(unlink, json=body | {"confirmed": True}).is_success
    after = client.get(intel.CALENDAR).json()["plans"]
    assert "campaign_name" not in after[0]
    assert before == [after[0] | {"campaign_name": owner["name"]}]
    desk(client.post(f"{PATH}/{other['id']}/link", json=LINK))


def test_linked_draft_requires_current_review_and_never_publishes(tmp_path, monkeypatch):
    with sample.local(tmp_path) as c:
        assert c.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
        create(c)
        approved = sample.approve(c)
        before = c.get(sample.ONE).json()
        publications = c.get(publishing.PATH).json()
        attempts = []

        def offline(_socket, address):
            attempts.append(address)
            raise AssertionError("Campaign planning must stay offline")

        monkeypatch.setattr(socket.socket, "connect", offline)
        schedule = FIRST + "/schedule"
        stale = SLOT | {"target": {"run_id": 1, **sample.START}}
        assert c.post(schedule, json=stale).status_code == 409
        current = SLOT | {"target": {"run_id": 1, **approved}}
        data = desk(c.post(schedule, json=current))
        (item,) = data["campaigns"][0]["progress"]["items"]
        assert item["run_id"] == 1 and item["revision"] == approved["revision"]
        assert not data["records"] and not data["drafts"] and item["status"] == "approved"
        assert c.get(sample.ONE).json() == before
        assert c.get(publishing.PATH).json() == publications and not attempts
