"""Content calendar against temporary SQLite workspaces and the local publication ledger."""

import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
import test_covers as sample
import test_publishing as desk
import test_xhs_assistant as xhs
from alembic import command
from sqlalchemy import event, inspect
from test_event_log import events, trace
from test_publishing import client as client

from app.schema import migration_config

PATH = sample.BASE + "/calendar"
OTHER = "/api/products/2/calendar"
FIRST = PATH + "/1"
CANCEL = {"version": 1, "confirmed": True}
IDEA = {"topic": "校园读书会", "channel": "B站", "kind": "短文"}
PLAN = {"planned_at": "2024-02-29T09:15", "note": "核对活动时间", "target": IDEA}
LINKED = PLAN | {"target": {"run_id": 1, **sample.START}}


def overview(response, status=200):
    assert response.status_code == status, response.text
    trace(response)
    data = response.json()
    assert set(data) == {"now", "plans", "drafts", "records"}
    assert datetime.fromisoformat(data["now"]).utcoffset() == timedelta(hours=8)
    return data


def linked(client):
    return PLAN | {"target": {"run_id": 1, **sample.expected(client)}}


def test_ideas_sorted_to_the_minute_and_no_implicit_publication(client, tmp_path):
    before = client.get(sample.ONE).json()
    first = PLAN | {"note": "  上篇\r\n下篇  ", "target": IDEA | {"topic": " 校园读书会 "}}
    data = overview(client.post(PATH, json=first), 201)
    assert data["plans"] == [
        dict(
            **IDEA,
            id=1,
            version=1,
            note="上篇\n下篇",
            planned_at=PLAN["planned_at"],
            run_id=None,
            revision=None,
            record_id=None,
        )
    ]
    assert client.post(PATH, json=PLAN).status_code == 409
    for change in [
        {"planned_at": "2099-12-31T23:59", "note": "甲" * 300},
        {"planned_at": "2000-01-01T00:00", "note": ""},
        {"target": IDEA | {"channel": "X"}},
        {"target": IDEA | {"topic": "乙" * 120}},
    ]:
        data = overview(client.post(PATH, json=PLAN | change), 201)
    assert [row["id"] for row in data["plans"]] == [3, 1, 4, 5, 2]
    assert client.put(PATH + "/2", json=PLAN | {"version": 1}).status_code == 409
    with sample.local(tmp_path) as fresh:
        persisted = overview(fresh.get(PATH))
        assert persisted["plans"] == data["plans"]
        assert len(persisted["drafts"]) == 1 and not persisted["records"]
        assert fresh.get(sample.ONE).json() == before
        assert not fresh.get(desk.PATH).json()["records"]


def test_strict_local_minutes_text_and_exclusive_target(client):
    for date in (
        "1999-12-31T23:59",
        "2100-01-01T00:00",
        "2023-02-29T00:00",
        "2024-04-31T00:00",
        "2024-02-29",
        "2024-02-29T24:00",
        "2024-02-29T23:60",
        "2024-02-29 09:00",
        "2024-2-29T09:00",
        "2024-02-29T9:00",
        "2024-02-29T09:00:00",
        "2024-02-29T09:00Z",
        "2024-02-29T09:00+08:00",
        1720000000,
    ):
        assert client.post(PATH, json=PLAN | {"planned_at": date}).status_code == 422, date
    for target in [
        *(IDEA | {"topic": topic} for topic in (" ", "上\n下", "甲" * 121, "\u200b")),
        IDEA | {"channel": "未知平台"},
        IDEA | {"kind": "视频"},
        IDEA | LINKED["target"],
        sample.START,
        {"run_id": 1, "revision": 1},
        LINKED["target"] | {"event_id": -1},
        LINKED["target"] | {"run_id": True},
    ]:
        assert client.post(PATH, json=PLAN | {"target": target}).status_code == 422, target
    for body in [
        PLAN | {"note": None},
        PLAN | {"note": "甲" * 301},
        PLAN | {"note": "上\x00下"},
        PLAN | {"publish": True},
        {"planned_at": PLAN["planned_at"], "target": IDEA},
    ]:
        assert client.post(PATH, json=body).status_code == 422
    assert not overview(client.get(PATH))["plans"]


def test_product_boundaries_and_missing_targets(client):
    overview(client.post(PATH, json=PLAN), 201)
    assert client.get("/api/products/900/calendar").status_code == 404
    assert client.post("/api/products/900/calendar", json=PLAN).status_code == 404
    assert client.post(OTHER, json=LINKED).status_code == 404
    missing = LINKED | {"target": {"run_id": 1234, **sample.START}}
    assert client.post(PATH, json=missing).status_code == 404
    for path in (OTHER + "/1", PATH + "/900"):
        assert client.put(path, json=PLAN | {"version": 1}).status_code == 404
        assert client.post(path + "/cancel", json=CANCEL).status_code == 404
    overview(client.post(OTHER, json=PLAN | {"note": "另一个产品"}), 201)
    assert client.put(OTHER + "/2", json=LINKED | {"version": 1}).status_code == 404
    desk.start(client)
    other = overview(client.get(OTHER))
    assert not other["drafts"] and not other["records"]
    assert [plan["note"] for plan in other["plans"]] == ["另一个产品"]
    assert [plan["note"] for plan in overview(client.get(PATH))["plans"]] == [PLAN["note"]]


def test_validation_and_conflict_logs_do_not_include_plan_contents(client):
    private = PLAN | {"note": "私人备注", "target": IDEA | {"topic": "未公开选题"}}
    overview(client.post(PATH, json=private), 201)
    for body, status in ((private, 409), (private | {"planned_at": "非法时间"}, 422)):
        response = client.post(PATH, json=body)
        assert response.status_code == status
        [entry] = events(client, source="calendar", q=trace(response))["items"]
        assert entry["status"] == status
        for text in ("私人备注", "未公开选题", "非法时间"):
            assert text not in str(entry) + response.text


def test_overdue_approved_plan_stays_local_and_calendar_reads_metadata_only(client, monkeypatch):
    xhs.prepare(client)
    before = client.get(desk.PATH).json()
    statements = []
    attempts = []

    def offline(_socket, address):
        attempts.append(address)
        raise AssertionError("A local calendar must never contact a platform")

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    monkeypatch.setattr(socket.socket, "connect", offline)
    overview(client.post(PATH, json=linked(client)), 201)
    engine = client.app.state.engine
    event.listen(engine, "before_cursor_execute", capture)
    try:
        data = overview(client.get(PATH))
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert not data["records"] and data["drafts"][0]["status"] == "approved"
    assert client.get(desk.PATH).json() == before and not attempts
    assert statements and all(sql.startswith(("begin", "select")) for sql in statements)
    assert all(column not in " ".join(statements) for column in (".body", ".excerpts", ".metrics"))


def test_stale_review_event_revision_and_explicit_relink(client):
    data = overview(client.post(PATH, json=LINKED), 201)
    card = client.get(sample.ONE).json()["card"]
    fields = ("id", "revision", "event_id", "title", "topic", "channel", "kind", "status")
    assert data["drafts"] == [{key: card[key] for key in fields} | {"record_id": None}]
    [original] = data["plans"]
    assert original["topic"] == (card["title"] or card["topic"])
    assert original["revision"] == 1 and original["run_id"] == 1
    assert client.post(PATH, json=LINKED | {"planned_at": "2030-01-01T09:15"}).status_code == 409
    submitted = client.post(sample.ONE + "/decision", json=sample.START | {"action": "submit"})
    assert submitted.is_success
    [pending] = overview(client.get(PATH))["drafts"]
    assert pending["status"] == "pending" and pending["event_id"] != 0
    assert client.put(FIRST, json=LINKED | {"version": 1}).status_code == 409
    current = linked(client)
    saved = overview(client.put(FIRST, json=current | {"version": 1, "note": "待审核"}))
    assert saved["plans"][0]["version"] == 2
    xhs.edit(client, title="新稿", channel="微信公众号")
    changed = overview(client.get(PATH))
    assert changed["plans"] == saved["plans"]
    assert changed["drafts"][0]["revision"] == 2
    assert client.put(FIRST, json=current | {"version": 2}).status_code == 409
    latest = linked(client)
    result = overview(client.post(PATH, json=latest), 201)
    assert [row["revision"] for row in result["plans"]] == [1, 2]
    assert client.put(FIRST, json=latest | {"version": 2}).status_code == 409
    overview(client.post(PATH + "/2/cancel", json=CANCEL))
    [updated] = overview(client.put(FIRST, json=latest | {"version": 2}))["plans"]
    assert updated["version"] == 3 and updated["revision"] == 2
    assert updated["topic"] == "新稿" and updated["channel"] == "微信公众号"


def test_confirmed_cancellation_and_optimistic_lock(client):
    overview(client.post(PATH, json=PLAN), 201)
    assert client.put(FIRST, json=LINKED).status_code == 422
    for body in ({"version": 1}, CANCEL | {"confirmed": False}, CANCEL | {"confirmed": 1}):
        assert client.post(FIRST + "/cancel", json=body).status_code == 422
    [row] = overview(client.put(FIRST, json=LINKED | {"version": 1}))["plans"]
    assert row["run_id"] == 1 and row["version"] == 2
    assert client.put(FIRST, json=PLAN | {"version": 1}).status_code == 409
    assert client.post(FIRST + "/cancel", json=CANCEL).status_code == 409
    cancel = CANCEL | {"version": 2}
    assert not overview(client.post(FIRST + "/cancel", json=cancel))["plans"]
    assert client.post(FIRST + "/cancel", json=cancel).status_code == 409
    assert client.put(FIRST, json=PLAN | {"version": 2}).status_code == 409
    [replacement] = overview(client.post(PATH, json=LINKED), 201)["plans"]
    assert replacement["id"] != row["id"]


def test_untitled_draft_can_be_detached_without_modifying_the_manuscript(client):
    xhs.edit(client, title="")
    latest = linked(client)
    [row] = overview(client.post(PATH, json=latest), 201)["plans"]
    assert row["topic"] == sample.CHOICE["topic"]
    [idea] = overview(client.put(FIRST, json=PLAN | {"version": 1}))["plans"]
    assert idea["topic"] == IDEA["topic"] and idea["version"] == 2
    assert idea["run_id"] is None and idea["revision"] is None
    again = overview(client.post(PATH, json=latest), 201)
    assert len(again["plans"]) == 2 and again["drafts"][0]["title"] == ""


def test_two_clients_cannot_double_book_or_overwrite(client, tmp_path):
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        creates = [pool.submit(c.post, PATH, json=LINKED) for c in (client, peer)]
        assert sorted(task.result().status_code for task in creates) == [201, 409]
        edits = [
            pool.submit(c.put, FIRST, json=LINKED | {"note": note, "version": 1})
            for c, note in [(client, "甲"), (peer, "乙")]
        ]
        assert sorted(task.result().status_code for task in edits) == [200, 409]
        winner = next(task.result() for task in edits if task.result().is_success)
        [row] = overview(winner)["plans"]
        assert row["version"] == 2 and overview(client.get(PATH))["plans"] == [row]


@pytest.mark.parametrize("manual", [False, True])
def test_record_freezes_link_until_undone(client, manual):
    xhs.prepare(client)
    plan = linked(client)
    overview(client.post(PATH, json=plan), 201)
    endpoint, payload = (
        (xhs.MANUAL, xhs.report(client)) if manual else (xhs.SIMULATE, desk.payload(client))
    )
    result = client.post(endpoint, json=payload)
    assert result.status_code == 201
    published = result.json()["records"][0]["record"]
    data = overview(client.get(PATH))
    assert data["drafts"][0]["status"] == "approved"
    assert data["drafts"][0]["record_id"] == data["plans"][0]["record_id"] == published["id"]
    assert data["records"] == [
        dict(
            id=published["id"],
            run_id=1,
            revision=3,
            channel="小红书",
            kind="短帖",
            topic=sample.CHOICE["topic"],
            title=xhs.TITLE,
            account_name="松页校园号",
            created_at=published["created_at"],
            manual=manual,
            current=True,
        )
    ]
    assert client.post(PATH, json=plan).status_code == 409
    assert client.put(FIRST, json=PLAN | {"version": 1}).status_code == 409
    assert client.post(FIRST + "/cancel", json=CANCEL).status_code == 409
    assert client.post(xhs.UNDO, json={"version": 1}).is_success
    freed = overview(client.get(PATH))
    assert not freed["records"]
    assert freed["drafts"][0]["record_id"] is None and freed["plans"][0]["record_id"] is None
    overview(client.put(FIRST, json=plan | {"version": 1, "note": "重新核对"}))
    assert client.post(endpoint, json=payload | {"previous_id": 1}).status_code == 201
    retry = overview(client.get(PATH))
    assert [record["id"] for record in retry["records"]] == [2]
    assert retry["plans"][0]["record_id"] == retry["drafts"][0]["record_id"] == 2


def test_new_revision_never_inherits_publication_or_plan(client):
    overview(client.post(PATH, json=LINKED), 201)
    desk.start(client)
    old = overview(client.get(PATH))
    xhs.edit(client)
    new = overview(client.post(PATH, json=linked(client)), 201)
    assert new["plans"][0] == old["plans"][0]
    assert new["records"] == [old["records"][0] | {"current": False}]
    assert new["drafts"][0]["record_id"] is None and new["plans"][1]["record_id"] is None
    assert client.put(FIRST, json=PLAN | {"version": 1}).status_code == 409
    assert client.post(FIRST + "/cancel", json=CANCEL).status_code == 409
    desk.start(client)
    another = sample.CHOICE | {"topic": "阅读分享"}
    assert client.post(sample.BASE + "/drafts/template", json=another).status_code == 201
    both = overview(client.get(PATH))
    assert [record["id"] for record in both["records"]] == [2, 1]
    assert [draft["id"] for draft in both["drafts"]] == [2, 1]
    assert [row["record_id"] for row in both["plans"]] == [1, 2]


def test_upgrade_keeps_existing_ledger_and_downgrade_protects_cancelled_plans(tmp_path):
    config = migration_config()
    with sample.local(tmp_path) as client:
        assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
        desk.add_account(client)
        desk.start(client)
        with client.app.state.engine.connect() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0016_prompts")
            assert "calendar_plans" not in inspect(connection).get_table_names()
    with sample.local(tmp_path) as fresh:
        data = overview(fresh.get(PATH))
        assert not data["plans"] and data["drafts"][0]["record_id"] == data["records"][0]["id"]
        assert fresh.post(PATH, json=linked(fresh)).status_code == 409
        overview(fresh.post(PATH, json=PLAN), 201)
        overview(fresh.post(FIRST + "/cancel", json=CANCEL))
        with fresh.app.state.engine.connect() as connection:
            config.attributes["connection"] = connection
            with pytest.raises(RuntimeError, match="取消历史"):
                command.downgrade(config, "0016_prompts")
