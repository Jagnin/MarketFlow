"""Exercise the worker and SQLite through HTTP, with local fakes for all providers."""

import json
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import httpx2 as httpx
import pytest
import test_covers as covers
import test_planning as planning
import test_writing as writing
from test_writing import BATCH, CHOICE, DRAFTS, KEY, ROOT
from test_writing import upstream as upstream

from app.art import engine
from app.config import Settings

JOBS = ROOT + "/jobs"
OTHER = "/api/products/2/jobs"
PAIR = BATCH | {"targets": BATCH["targets"][:2]}


@pytest.fixture
def client(tmp_path, upstream, monkeypatch):
    monkeypatch.setattr(engine, "installed", lambda: True)
    monkeypatch.setattr(engine, "_run", lambda *a, **kw: pytest.fail("Unexpected engine call"))
    with writing.workspace(Settings(tmp_path, deepseek_key=KEY, local_art=True)) as client:
        yield client


def submit(client, path, body, request_id=None, expected=202):
    response = client.post(
        path, json=body, headers={"X-MarketFlow-Job": request_id or str(uuid4())}
    )
    assert response.status_code == expected, response.text
    if expected == 202:
        job = response.json()
        assert job["product_id"] == 1
        return f"{JOBS}/{job['id']}"


def finished(client, url, kind, status="succeeded"):
    deadline = monotonic() + 10
    while True:
        response = client.get(url)
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] not in {"queued", "running", "cancelling"}:
            break
        assert monotonic() < deadline, job
        sleep(0.02)
    assert job["kind"] == kind and job["status"] == status, job
    events = job["events"]
    assert events[0]["status"] == "queued" and events[-1]["status"] == status
    assert any(e["status"] == "running" for e in events)
    assert all(e["at"] and e["message"] for e in events)
    assert job["result_available"]
    return job


@pytest.mark.parametrize(("suffix", "body", "count"), [("", CHOICE, 1), ("/batch", PAIR, 2)])
def test_template_once_and_product_scoped(client, upstream, suffix, body, count):
    path, request_id = DRAFTS + suffix + "/template", str(uuid4())
    url = submit(client, path, body, request_id)
    job = finished(client, url, "template")
    assert job["completed"] == job["total"] == count
    assert submit(client, path, body, request_id) == url
    submit(client, path, body | {"topic": "另一个选题"}, request_id, expected=409)
    result = client.get(url + "/result").json()
    drafts = result["drafts"] if suffix else [result]
    assert job["draft_ids"] == [d["id"] for d in drafts]
    assert len(drafts) == len(client.get(DRAFTS).json()["drafts"]) == count
    assert all(d["model"] == "mock" and d["cost_micro"] == 0 for d in drafts)
    [listed] = client.get(JOBS).json()["jobs"]
    assert listed["id"] == job["id"] and listed["status"] == "succeeded"
    assert listed["topic"] == body["topic"]
    assert listed["targets"] == {str(d["id"]): f"{d['channel']} · {d['kind']}" for d in drafts}
    assert drafts[0]["body"] not in str(listed)
    other = f"{OTHER}/{job['id']}"
    assert client.get(OTHER).json()["jobs"] == []
    assert client.get(other).status_code == 404
    assert client.get(other + "/result").status_code == 404
    assert client.post(other + "/cancel", json={}).status_code == 404
    assert not upstream["calls"]


def test_paid_single_requires_confirmation_and_deduplicates(client, upstream):
    path, request_id = DRAFTS + "/confirm", str(uuid4())
    quote = writing.preview(client)
    body = {"ticket": quote["ticket"], "confirm_charge": True}
    submit(client, path, body | {"confirm_charge": False}, expected=403)
    assert not upstream["calls"] and not client.get(JOBS).json()["jobs"]
    url = submit(client, path, body, request_id)
    job = finished(client, url, "writing")
    assert submit(client, path, body, request_id) == url
    submit(client, path, body, expected=409)
    draft = client.get(url + "/result").json()
    assert job["draft_ids"] == [draft["id"]]
    assert draft["body"] == "示例正文" and draft["cost_micro"] == 740
    [request] = upstream["calls"]
    assert json.loads(request.content)["messages"] == quote["messages"]
    assert client.get(DRAFTS).json()["budget"]["today"] == 740


@pytest.mark.parametrize("cancel", [True, False], ids=["cancel-in-flight", "provider-error"])
def test_partial_batch_keeps_first_receipt_and_draft(client, upstream, caplog, cancel):
    path = DRAFTS + "/batch"
    quote = client.post(path + "/preview", json=PAIR).json()
    body = {"ticket": quote["ticket"], "confirm_charge": True}
    started, release = Event(), Event()

    def respond(request):
        if len(upstream["calls"]) > 1:
            return httpx.Response(429, json={"error": KEY + quote["ticket"]})
        started.set()
        assert release.wait(10)
        return httpx.Response(200, json=writing.success())

    upstream["handler"] = respond
    try:
        url = submit(client, path + "/confirm", body)
        assert started.wait(5)
        assert client.get(url).json()["status"] == "running"
        assert client.get(DRAFTS).json()["budget"]["held"] == quote["estimate_micro"]
        if cancel:
            response = client.post(url + "/cancel", json={})
            assert response.json()["status"] == "cancelling"
    finally:
        release.set()
    job = finished(client, url, "writing", "partial")
    assert job["completed"] == 1 and job["total"] == 2
    result = client.get(url + "/result").json()
    [draft] = result["drafts"]
    assert job["draft_ids"] == [draft["id"]]
    assert client.get(f"{DRAFTS}/{draft['id']}").json() == draft
    usage = client.get(DRAFTS).json()["budget"]
    assert usage["today"] == 740 + usage["held"]
    if cancel:
        assert len(upstream["calls"]) == 1 and usage["held"] == 0
        assert any(e["status"] == "cancelling" for e in job["events"])
    else:
        assert len(upstream["calls"]) == 2 and usage["held"] > 0
        assert result["error"]
    visible = str(job) + str(result) + client.get(JOBS).text + caplog.text
    for secret in (KEY, quote["ticket"], "private reasoning"):
        assert secret not in visible


def test_plan_and_image_are_previews_only(client, upstream, monkeypatch):
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    pages = [planning.COVER, planning.PAGE]
    upstream["result"]["choices"][0]["message"]["content"] = json.dumps({"pages": pages})
    quote = planning.preview(client)
    body = {"ticket": quote["ticket"], "confirm_charge": True}
    url = submit(client, planning.PLAN + "/confirm", body)
    plan = finished(client, url, "plan")
    assert plan["run_id"] == plan["revision"] == 1
    assert client.get(url + "/result").json()["pages"] == pages
    assert client.get(planning.PLAN).json()["plan"] is None

    data = covers.pixels(size=engine.SIZES["square"])
    monkeypatch.setattr(engine, "generate", lambda prompt, shape: data)
    url = submit(client, covers.ONE + "/cover/generate", covers.DRAW)
    image = finished(client, url, "image")
    assert image["run_id"] == image["revision"] == 1
    response = client.get(url + "/result")
    assert response.headers["content-type"] == "image/png" and response.content == data
    assert covers.expected(client) == covers.START
    assert not client.get(covers.ONE).json()["card"]["has_cover"]
    assert len(upstream["calls"]) == 1
    assert client.get(DRAFTS).json()["budget"]["today"] == 740
