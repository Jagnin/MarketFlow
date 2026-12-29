"""Verify end-to-end job correlation with mocked model responses and disposable data."""

from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import httpx2 as httpx
import pytest
import test_writing as writing
from test_event_log import CONFIRMED, REPORT, events, trace
from test_job_limits import wait_for
from test_jobs import CHOICE, DRAFTS, JOBS, PAIR
from test_jobs import client as client
from test_writing import upstream as upstream

from app.config import Settings
from app.writing import service


def start(client, path, data):
    headers = {"X-MarketFlow-Job": str(uuid4())}
    response = client.post(path, json=data, headers=headers)
    assert response.status_code == 202
    return response.json()["id"], trace(response), headers


def history(client, key, *expected):
    # Worker diagnostics follow the committed terminal state in a separate store.
    deadline = monotonic() + 5
    while True:
        entries = events(client, q=key)["items"]
        if len(entries) >= len(expected) or monotonic() >= deadline:
            break
        sleep(0.02)
    assert [e["code"] for e in entries] == list(expected)
    return entries


def test_replay_and_polling_do_not_duplicate_job_events(client):
    path = DRAFTS + "/template"
    job, first, headers = start(client, path, CHOICE)
    wait_for(client, f"{JOBS}/{job}", "succeeded")
    replay = client.post(path, json=CHOICE, headers=headers)
    assert replay.json()["id"] == job
    assert trace(replay) != first and not events(client, q=trace(replay))["items"]
    rows = history(client, first, "job_completed", "job_started")
    assert all(e["job_id"] == job and e["source"] == "writing" for e in rows)
    assert rows[0]["elapsed_ms"] >= 0
    assert events(client, source="jobs", q=first)["items"] == rows
    client.app.state.journal.emit("writing", "job_started", job_id=job * 10)
    assert events(client, q=f"#{job}")["items"] == rows
    assert CHOICE["topic"] not in str(rows)


def test_worker_exception_never_exposes_exception_text(client, tmp_path, monkeypatch, caplog):
    marker = "private-test-exception"

    def fail(*args, **kwargs):
        raise RuntimeError(marker)

    monkeypatch.setattr(service, "template", fail)
    job, ref, _ = start(client, DRAFTS + "/template", CHOICE)
    task = wait_for(client, f"{JOBS}/{job}", "failed")
    rows = history(client, ref, "unexpected_error", "job_started")
    assert rows[0]["job_id"] == job
    report = client.post(REPORT, json=CONFIRMED).json()
    assert marker not in str((report, task, rows, caplog.text))
    assert marker.encode() not in (tmp_path / "logs/events.sqlite3").read_bytes()


@pytest.mark.parametrize(
    ("status", "expected"),
    [(401, "provider_auth"), (402, "provider_balance"), (429, "provider_limit")],
)
def test_provider_refusal_grouped_by_cause_and_never_retried(client, upstream, status, expected):
    secret = "private-upstream-message"
    upstream.update(status=status, result={"error": secret})
    ticket = writing.preview(client)["ticket"]
    body = {"ticket": ticket, "confirm_charge": True}
    job, ref, _ = start(client, DRAFTS + "/confirm", body)
    wait_for(client, f"{JOBS}/{job}", "failed")
    [failure, _] = history(client, ref, expected, "job_started")
    assert failure["job_id"] == job and failure["hint"]
    assert len(upstream["calls"]) == 1
    report = client.post(REPORT, json=CONFIRMED).text
    assert all(s not in report for s in (secret, writing.KEY, ticket, CHOICE["topic"]))


@pytest.mark.parametrize("cancel", [True, False], ids=["user-stopped", "provider-error"])
def test_partial_job_distinguishes_saved_work_and_provider_error(client, upstream, cancel):
    started, proceed = Event(), Event()

    def respond(_request):
        if len(upstream["calls"]) == 1:
            started.set()
            assert proceed.wait(5)
            return httpx.Response(200, json=writing.success())
        return httpx.Response(429, json={})

    upstream["handler"] = respond
    quote = client.post(DRAFTS + "/batch/preview", json=PAIR).json()
    payload = {"ticket": quote["ticket"], "confirm_charge": True}
    job, ref, _ = start(client, DRAFTS + "/batch/confirm", payload)
    try:
        if cancel:
            assert started.wait(5)
            assert client.post(f"{JOBS}/{job}/cancel", json={}).json()["status"] == "cancelling"
    finally:
        proceed.set()
    wait_for(client, f"{JOBS}/{job}", "partial")
    if cancel:
        entries = history(client, ref, "job_partial", "job_started")
        assert len(upstream["calls"]) == 1
    else:
        entries = history(client, ref, "job_partial", "provider_limit", "job_started")
        assert len(upstream["calls"]) == 2
    assert {e["job_id"] for e in entries} == {job}


def test_budget_exhaustion_and_key_check_are_distinct_from_generic_errors(tmp_path, upstream):
    with writing.workspace(Settings(tmp_path, deepseek_key=writing.KEY, daily_budget=0)) as app:
        refusal = app.post(DRAFTS + "/preview", json=CHOICE)
        assert refusal.status_code == 409 and not upstream["calls"]
        history(app, trace(refusal), "budget_exceeded")
        upstream.update(status=401, result={})
        check = app.post(DRAFTS + "/check-key", json={})
        assert check.status_code == 502 and len(upstream["calls"]) == 1
        history(app, trace(check), "provider_auth")
