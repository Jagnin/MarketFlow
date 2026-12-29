"""Exercise the full read-only dashboard route in a disposable workspace."""

import socket

import pytest
from sqlalchemy import event
from test_accounts import ACCOUNT, ENTRY
from test_event_log import events, trace
from test_library import workspace
from test_writing import CHOICE, ROOT

from app.accounts import service as accounts
from app.dashboard import api
from app.writing import service as writing

DASHBOARD = ROOT + "/dashboard"
NOW = "2024-03-02T00:01:00+08:00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "timestamp", lambda: NOW)
    monkeypatch.setattr(accounts, "today", lambda: NOW[:10])
    with workspace(tmp_path, demo=True) as client:
        yield client


def overview(client, url=DASHBOARD, **params):
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    trace(response)
    return response.json()


def test_window_defaults_to_seven_beijing_days_including_today(client):
    week = overview(client)
    assert week == overview(client, days=7)
    assert week["generated_at"] == NOW
    assert (week["start"], week["end"]) == ("2024-02-25", "2024-03-02")
    assert week["channels"] == {"accounts": [], "publications": []}
    assert week["operations"]["costs"] == []
    assert len(week["operations"]["production"]) == 7
    month = overview(client, days=30)
    assert (month["start"], month["end"]) == ("2024-02-02", "2024-03-02")
    assert len(month["operations"]["production"]) == 30


def test_new_local_records_are_visible_only_for_their_product_and_window(client, monkeypatch):
    other = "/api/products/2/dashboard"
    empty = overview(client, other)
    created = client.post(ROOT + "/accounts", json=ACCOUNT)
    assert created.status_code == 201
    account = created.json()["accounts"][0]
    path = f"{ROOT}/accounts/{account['id']}/entries"
    earlier = ENTRY | {"day": "2024-02-24"}
    for entry in (earlier, ENTRY):
        assert client.post(path, json=entry | {"previous": None}).status_code == 200
    monkeypatch.setattr(writing, "timestamp", lambda: "2024-02-29T12:00:00+08:00")
    draft = client.post(ROOT + "/drafts/template", json=CHOICE)
    assert draft.status_code == 201, draft.text

    current = overview(client)
    assert current["channels"]["accounts"] == [ACCOUNT | {"id": account["id"], "entries": [ENTRY]}]
    assert current["operations"]["review"]["draft"] == 1
    days = current["operations"]["production"]
    assert [d for d in days if d["drafts"]] == [{"day": ENTRY["day"], "drafts": 1}]
    assert CHOICE["topic"] not in str(current)
    assert repr(draft.json()["body"]) not in repr(current)
    assert overview(client, days=30)["channels"]["accounts"][0]["entries"] == [earlier, ENTRY]
    assert overview(client, other) == empty


def test_unknown_product_and_invalid_parameters_are_logged_without_query_values(client):
    missing = client.get("/api/products/999/dashboard")
    assert missing.status_code == 404
    assert events(client, source="dashboard", q=trace(missing))["items"][0]["code"] == "not_found"
    for query in ("days=0", "days=31", "days=7.0", "days=", "days=private-input", "unknown=1"):
        response = client.get(f"{DASHBOARD}?{query}")
        assert response.status_code == 422
        assert "7" in response.json()["detail"] and "30" in response.json()["detail"]
        entries = events(client, source="dashboard", q=trace(response))["items"]
        assert len(entries) == 1 and entries[0]["code"] == "validation_failed"
        assert "private-input" not in response.text + str(entries)
    assert client.get("/api/products/0/dashboard").status_code == 422


def test_dashboard_reads_one_snapshot_without_writing_or_connecting(client, monkeypatch):
    attempts = []

    def offline(_socket, address):
        attempts.append(address)
        raise AssertionError("Dashboard must not make network requests")

    monkeypatch.setattr(socket.socket, "connect", offline)
    engine = client.app.state.engine
    statements = []

    def inspect(conn, cursor, statement, parameters, context, executemany):
        command = statement.split()[0].upper()
        statements.append((command, conn.connection.driver_connection.in_transaction))

    event.listen(engine, "before_cursor_execute", inspect)
    try:
        overview(client)
    finally:
        event.remove(engine, "before_cursor_execute", inspect)
    assert statements[0][0] == "BEGIN"
    assert len(statements) > 1 and set(statements[1:]) == {("SELECT", True)}
    assert client.post(DASHBOARD, json={}).status_code == 405
    assert not attempts
