"""Billing and drawing gates use current workspace choices, including queued work."""

from threading import Event

import httpx2 as httpx
import pytest
import test_covers as covers
import test_planning as planning
import test_writing as writing
from test_job_limits import wait_for
from test_jobs import CHOICE, DRAFTS, PAIR, finished, submit
from test_jobs import client as client
from test_system_settings import DIAGNOSTICS, URL, reset, update
from test_writing import upstream as upstream

from app.art import engine
from app.writing import service


def test_switching_to_template_revokes_paid_previews_even_after_reset(client, upstream):
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    article = writing.preview(client)
    plan = planning.preview(client)
    update(client, generator="mock")
    assert not client.get(DRAFTS).json()["enabled"]
    assert not client.get(planning.PLAN).json()["enabled"]
    assert client.post(DRAFTS + "/check-key", json={}).status_code == 403
    assert client.post(DRAFTS + "/preview", json=CHOICE).status_code == 403
    assert client.post(planning.PLAN + "/preview", json=planning.BRIEF).status_code == 403
    reset(client)
    assert writing.confirm(client, article).status_code == 409
    assert planning.confirm(client, plan).status_code == 409
    assert not upstream["calls"]


@pytest.mark.parametrize("limit", ["daily_limit", "monthly_limit"])
def test_zero_budget_blocks_writing_and_plans_without_resetting_usage(client, upstream, limit):
    assert writing.confirm(client, writing.preview(client)).is_success
    state = update(client, **{limit: 0})
    assert state["budget"]["today"] == state["budget"]["month"] == 740
    assert client.post(DRAFTS + "/preview", json=CHOICE).status_code == 409
    assert client.post(planning.PLAN + "/preview", json=planning.BRIEF).status_code == 409
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    assert reset(client)["budget"]["month"] == 740
    assert len(upstream["calls"]) == 1


def test_budget_change_mid_batch_stops_next_request_and_releases_hold(client, upstream):
    path = DRAFTS + "/batch"
    quote = client.post(path + "/preview", json=PAIR).json()
    started, release = Event(), Event()

    def respond(_request):
        started.set()
        assert release.wait(10)
        return httpx.Response(200, json=writing.success())

    upstream["handler"] = respond
    try:
        url = submit(client, path + "/confirm", {"ticket": quote["ticket"], "confirm_charge": True})
        assert started.wait(5)
        assert client.get(DIAGNOSTICS).json()["active_jobs"] == 1
        assert update(client, daily_limit=0)["budget"]["held"] == quote["estimate_micro"]
    finally:
        release.set()
    job = finished(client, url, "writing", "partial")
    assert "模型或预算已调整" in job["message"]
    assert client.get(url + "/result").json()["skipped"] == 1
    assert len(upstream["calls"]) == 1
    usage = client.get(URL).json()["budget"]
    assert usage["today"] == 740 and usage["held"] == 0 and usage["daily_limit"] == 0


def test_queued_paid_work_rechecks_workspace_before_start(client, upstream, monkeypatch):
    started, release = Event(), Event()
    template = service.template

    def wait(*args, **kwargs):
        started.set()
        assert release.wait(10)
        return template(*args, **kwargs)

    monkeypatch.setattr(service, "template", wait)
    try:
        local = submit(client, DRAFTS + "/template", CHOICE)
        assert started.wait(5)
        quote = writing.preview(client)
        paid = submit(
            client, DRAFTS + "/confirm", {"ticket": quote["ticket"], "confirm_charge": True}
        )
        assert client.get(paid).json()["status"] == "queued"
        update(client, generator="mock")
        reset(client)
    finally:
        release.set()
    finished(client, local, "template")
    assert not wait_for(client, paid, "failed")["result_available"]
    assert client.get(URL).json()["budget"]["today"] == 0
    assert not upstream["calls"]


def test_drawing_switch_gates_queue_but_preserves_text_authorization(client, upstream, monkeypatch):
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    approved = writing.preview(client)
    data = covers.pixels(size=engine.SIZES["square"])
    started, release = Event(), Event()
    calls = []

    def draw(prompt, _shape):
        calls.append(prompt)
        started.set()
        assert release.wait(10)
        return data

    monkeypatch.setattr(engine, "generate", draw)
    path = covers.ONE + "/cover/generate"
    try:
        first = submit(client, path, covers.DRAW)
        assert started.wait(5)
        second = submit(client, path, covers.DRAW | {"prompt": "另一张图"})
        update(client, local_art=False)
        assert client.get(covers.ONE + "/cover/status").json() == {
            "enabled": False,
            "installed": False,
        }
        assert client.post(path, json=covers.DRAW).status_code == 403
    finally:
        release.set()
    finished(client, first, "image")
    assert "停用" in wait_for(client, second, "failed")["message"]
    assert calls == [covers.DRAW["prompt"]]
    assert writing.confirm(client, approved).status_code == 201
    assert len(upstream["calls"]) == 1
