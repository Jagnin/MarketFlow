"""Exercise HTTP diagnostics in disposable workspaces without external services."""

import re
import sqlite3
from contextlib import closing
from datetime import datetime

from starlette.routing import Route
from test_library import BASE
from test_library import client as client
from test_writing import KEY, workspace

from app.config import DATABASE_NAME, Settings

LOGS = "/api/settings/logs"
REPORT = LOGS + "/report"
TRACE = "X-MarketFlow-Trace"
CONFIRMED = {"confirmed": True}


def trace(response):
    value = response.headers[TRACE]
    assert re.fullmatch("[0-9a-f]{16}", value)
    assert response.headers["cache-control"] == "no-store"
    return value


def invalid_name(client):
    response = client.post(BASE, json={"name": "private-product-" * 5})
    assert response.status_code == 422
    return trace(response)


def events(client, **params):
    response = client.get(LOGS, params=params)
    assert response.status_code == 200, response.text
    trace(response)
    return response.json()


def test_validation_is_searchable_by_trace_without_recording_payload(client):
    first = invalid_name(client)
    second = invalid_name(client)
    assert first != second
    result = events(client, level="warning", source="library", days=1, q=first)
    assert result["total"] == 1 and result["storage"] == "disk"
    assert result["counts"]["warning"] == 1 and result["next_cursor"] is None
    [item] = result["items"]
    assert item["trace_id"] == first and item["status"] == 422
    assert item["code"] == "validation_failed" and item["level"] == "warning"
    assert item["source"] == "library" and item["job_id"] is None
    assert item["message"] and item["hint"] and item["elapsed_ms"] >= 0
    assert datetime.fromisoformat(item["at"]).tzinfo is not None
    assert "private-product" not in str(result)
    assert not events(client, level="error", q=first)["items"]
    assert not events(client, source="database", q=first)["items"]
    assert not events(client, q="private-product")["items"]


def test_unexpected_error_is_safe_across_http_log_report_and_disk(tmp_path, caplog):
    # Register this route on a single test app, before its optional static mount.
    async def explode(request):
        body = await request.json()
        raise RuntimeError(f"provider-private-detail {tmp_path} {KEY} {body['prompt']}")

    markers = (
        KEY,
        tmp_path.name,
        "provider-private-detail",
        "synthetic-body",
        "synthetic-path",
        "synthetic-query",
        "synthetic-header",
        "synthetic-cookie",
        "synthetic-search",
        "0123456789abcdef",
    )
    with workspace(Settings(tmp_path, demo=False, deepseek_key=KEY)) as app_client:
        app_client.app.router.routes.insert(
            0, Route("/api/fault/{part}", explode, methods=["POST"])
        )
        response = app_client.post(
            "/api/fault/synthetic-path?token=synthetic-query",
            headers={
                TRACE: "0123456789abcdef",
                "Authorization": "Bearer synthetic-header",
                "Cookie": "session=synthetic-cookie",
            },
            json={"prompt": "synthetic-body"},
        )
        assert response.status_code == 500 and response.json()["detail"]
        ref = trace(response)
        assert ref != "0123456789abcdef"
        listing = events(app_client)
        [failure] = events(app_client, q=ref)["items"]
        assert failure["level"] == "error" and failure["status"] == 500
        assert failure["code"] == "unexpected_error"
        report = app_client.post(REPORT, json=CONFIRMED)
        assert report.status_code == 200
        assert any(event["trace_id"] == ref for event in report.json()["events"])
        empty = app_client.post(
            REPORT, json={**CONFIRMED, "filters": {"days": 7, "q": "synthetic-search"}}
        )
        assert empty.status_code == 200 and empty.json()["events"] == []
        assert app_client.get("/api/health").status_code == 200
    public = str((response.json(), listing, report.json(), empty.json(), caplog.text))
    saved = (tmp_path / "logs" / "events.sqlite3").read_bytes()
    for marker in markers:
        assert marker not in public
        assert marker.encode() not in saved


def test_cursor_and_confirmed_report_keep_only_matching_records(client):
    refs = [invalid_name(client) for _ in range(3)]
    filters = {"days": 7, "level": "warning", "source": "library", "q": "validation_failed"}
    first = events(client, **filters, limit=2)
    assert first["total"] == 3 and first["next_cursor"]
    assert [row["trace_id"] for row in first["items"]] == [refs[2], refs[1]]
    refs.append(invalid_name(client))
    second = events(client, **filters, limit=2, cursor=first["next_cursor"])
    assert [row["trace_id"] for row in second["items"]] == [refs[0]]
    assert second["next_cursor"] is None
    report = client.post(REPORT, json={**CONFIRMED, "filters": filters})
    assert report.status_code == 200
    trace(report)
    assert report.headers["content-type"].startswith("application/json")
    assert "attachment" in report.headers["content-disposition"]
    assert [row["trace_id"] for row in report.json()["events"]] == refs[::-1]


def test_reports_bound_the_export_without_truncating_log_history(client):
    refs = [invalid_name(client) for _ in range(101)]
    filters = {"days": 7, "q": "validation_failed"}
    report = client.post(REPORT, json={**CONFIRMED, "filters": filters})
    assert report.status_code == 200
    assert [row["trace_id"] for row in report.json()["events"]] == list(reversed(refs[-100:]))
    assert events(client, **filters)["total"] == 101


def test_invalid_filters_and_unconfirmed_or_foreign_exports_are_rejected(client):
    for query in (
        {"days": 2},
        {"source": "anything"},
        {"level": "invalid"},
        {"limit": 0},
        {"q": "x" * 81},
    ):
        assert client.get(LOGS, params=query).status_code == 422
    for body in (
        {},
        {"confirmed": 1},
        {"confirmed": "yes"},
        {**CONFIRMED, "path": "outside"},
        {**CONFIRMED, "filters": {"days": 7, "raw": True}},
    ):
        assert client.post(REPORT, json=body).status_code == 422
    assert client.post(REPORT, json={"confirmed": False}).status_code == 403
    for headers in (
        {"X-MarketFlow": ""},
        {"Origin": "https://foreign.invalid"},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        rejected = client.post(REPORT, json=CONFIRMED, headers=headers)
        assert rejected.status_code == 403 and "content-disposition" not in rejected.headers
        trace(rejected)


def test_history_survives_restart_but_never_crosses_workspaces(tmp_path):
    primary = Settings(tmp_path / "primary", demo=False)
    with workspace(primary) as first:
        ref = invalid_name(first)
        [original] = events(first, q=ref)["items"]
    with workspace(Settings(tmp_path / "another", demo=False)) as other:
        assert not events(other, q=ref)["items"]
        assert ref not in other.post(REPORT, json=CONFIRMED).text
    with workspace(primary) as reopened:
        assert events(reopened, q=ref)["items"] == [original]


def test_logs_are_readable_while_workspace_database_is_locked(client, tmp_path):
    with client.app.state.engine.connect() as db:
        db.exec_driver_sql("PRAGMA busy_timeout=5")
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as locked:
        locked.execute("BEGIN EXCLUSIVE")
        failure = client.get("/api/health")
        assert failure.status_code == 503
        [entry] = events(client, q=trace(failure))["items"]
        assert entry["source"] == "database" and entry["status"] == 503
        assert "SELECT" not in str(entry) and tmp_path.name not in str(entry)
        assert entry["code"] == "database_busy"
        report = client.post(REPORT, json=CONFIRMED)
        assert report.status_code == 200 and report.json()["database_health"] == "unavailable"
        assert entry in report.json()["events"]
    assert client.get("/api/health").status_code == 200
