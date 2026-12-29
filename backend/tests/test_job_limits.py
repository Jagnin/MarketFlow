"""Pressure on the queue must not duplicate work or leak previews and credentials."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, BoundedSemaphore, Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
import test_covers as covers
import test_writing as writing
from alembic import command
from sqlalchemy.exc import OperationalError
from test_jobs import CHOICE, DRAFTS, finished, submit
from test_jobs import client as client
from test_writing import upstream as upstream

from app.art import engine
from app.jobs import runtime
from app.jobs.workspace import workspace_lock
from app.schema import migration_config
from app.writing import service


def wait_for(client, url, expected):
    deadline = monotonic() + 5
    while True:
        data = client.get(url).json()
        if data["status"] == expected:
            return data
        assert monotonic() < deadline, data
        sleep(0.02)


def test_image_queue_does_not_block_text_or_return_cancelled_previews(client, monkeypatch):
    started, release = Event(), Event()
    data = covers.pixels(size=engine.SIZES["square"])
    calls = []

    def draw(prompt, shape):
        calls.append(prompt)
        started.set()
        assert release.wait(10)
        return data

    monkeypatch.setattr(engine, "generate", draw)
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    path = covers.ONE + "/cover/generate"
    try:
        first = submit(client, path, covers.DRAW)
        assert started.wait(5)
        submit(client, path, covers.DRAW, expected=409)
        queued = submit(client, path, covers.DRAW | {"prompt": "田野"})
        assert client.get(queued).json()["status"] == "queued"
        text = submit(client, DRAFTS + "/template", CHOICE)
        finished(client, text, "template")
        assert client.post(first + "/cancel", json={}).json()["status"] == "cancelling"
        assert client.get(queued).json()["status"] == "queued"
    finally:
        release.set()
    assert not wait_for(client, first, "cancelled")["result_available"]
    assert client.get(first + "/result").status_code == 409
    finished(client, queued, "image")
    assert client.get(queued + "/result").content == data
    assert calls == [covers.DRAW["prompt"], "田野"]
    assert covers.expected(client) == covers.START


def test_busy_queue_keeps_ticket_then_expires_without_charge(client, upstream, monkeypatch):
    started, release = Event(), Event()
    original = service.template

    def block(*args, **kwargs):
        started.set()
        assert release.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "template", block)
    monkeypatch.setattr(client.app.state.jobs, "capacity", BoundedSemaphore(2))
    try:
        first = submit(client, DRAFTS + "/template", CHOICE)
        assert started.wait(5)
        second = submit(client, DRAFTS + "/template", CHOICE | {"topic": "测试排队"})
        ticket = writing.preview(client)["ticket"]
        body = {"ticket": ticket, "confirm_charge": True}
        submit(client, DRAFTS + "/confirm", body, expected=429)
        assert client.post(second + "/cancel", json={}).json()["status"] == "cancelled"
        paid = submit(client, DRAFTS + "/confirm", body)
        monkeypatch.setattr(runtime, "monotonic", lambda: monotonic() + 301)
    finally:
        release.set()
    finished(client, first, "template")
    assert "未调用模型" in wait_for(client, paid, "failed")["message"]
    assert client.get(DRAFTS).json()["budget"]["held"] == 0
    assert not upstream["calls"]


def test_only_final_metadata_is_retried_on_database_lock(client, upstream, monkeypatch):
    jobs = client.app.state.jobs
    real_finish = jobs._finish
    attempted = []

    def busy_once(job_id, result):
        attempted.append(job_id)
        if len(attempted) == 1:
            raise OperationalError("COMMIT", {}, Exception("database is locked"))
        return real_finish(job_id, result)

    monkeypatch.setattr(jobs, "_finish", busy_once)
    payload = {"ticket": writing.preview(client)["ticket"], "confirm_charge": True}
    url = submit(client, DRAFTS + "/confirm", payload)
    job = finished(client, url, "writing")
    assert attempted == [job["id"], job["id"]]
    assert len(upstream["calls"]) == 1
    assert len(client.get(DRAFTS).json()["drafts"]) == 1


def test_second_app_shares_queue_and_file_lock_blocks_another_owner(client):
    settings = client.app.state.settings
    with pytest.raises(RuntimeError, match="工作区正在使用"):
        with workspace_lock(settings.data_dir):
            pytest.fail("lock should already be held")
    with writing.workspace(settings) as other:
        assert other.app.state.jobs is client.app.state.jobs
        key = str(uuid4())
        url = submit(client, DRAFTS + "/template", CHOICE, key)
        assert submit(other, DRAFTS + "/template", CHOICE, key) == url
    finished(client, url, "template")


def test_concurrent_paid_confirmations_share_one_receipt(client, upstream):
    key = str(uuid4())
    body = {"ticket": writing.preview(client)["ticket"], "confirm_charge": True}
    gate = Barrier(2)

    def confirm():
        gate.wait(timeout=5)
        return submit(client, DRAFTS + "/confirm", body, key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(confirm) for _ in range(2)]
        first, second = (attempt.result(timeout=10) for attempt in attempts)
    assert first == second
    finished(client, first, "writing")
    assert len(upstream["calls"]) == 1
    assert client.get(DRAFTS).json()["budget"]["today"] == 740


def test_schedule_failure_is_terminal_and_downgrade_keeps_history(client, monkeypatch):
    def reject(*_args):
        raise RuntimeError("private exception")

    workers = client.app.state.jobs
    with monkeypatch.context() as patch:
        patch.setattr(workers, "schedule", reject)
        url = submit(client, DRAFTS + "/template", CHOICE)
    failed = client.get(url).json()
    assert failed["status"] == "failed" and failed["retryable"]
    assert "private exception" not in str(failed)
    retry = submit(client, url + "/retry", {})
    finished(client, retry, "template")
    config = migration_config()
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="后台任务记录"):
            command.downgrade(config, "0011_brand")
    assert client.get(url).json()["status"] == "failed"
    assert client.get(retry).json()["status"] == "succeeded"


def test_image_finishing_after_an_edit_is_not_offered(client, monkeypatch):
    assert client.post(DRAFTS + "/template", json=CHOICE).is_success
    started, release = Event(), Event()

    def draw(_prompt, shape):
        started.set()
        assert release.wait(10)
        return covers.pixels(size=engine.SIZES[shape])

    monkeypatch.setattr(engine, "generate", draw)
    try:
        url = submit(client, covers.ONE + "/cover/generate", covers.DRAW)
        assert started.wait(5)
        assert covers.attach(client, covers.pixels()).is_success
    finally:
        release.set()
    assert not wait_for(client, url, "failed")["result_available"]
    assert client.get(url + "/result").status_code == 409
    assert covers.expected(client)["revision"] == 2
