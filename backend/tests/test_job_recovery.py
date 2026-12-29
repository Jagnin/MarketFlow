"""Queued cancellation, replay and crash recovery in disposable SQLite workspaces."""

import json
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest
import test_planning as planning
from sqlalchemy.orm import Session
from test_jobs import JOBS, PAIR, finished, submit
from test_writing import CHOICE, DRAFTS, KEY, workspace
from test_writing import upstream as upstream

from app.config import Settings
from app.db import connect, migrate
from app.jobs import state
from app.jobs.models import Job
from app.library.demo import seed_examples
from app.providers import client as provider_client
from app.writing import service
from app.writing.models import DraftRun
from app.writing.schemas import Batch


def test_cancel_queued_template_and_retry_once(tmp_path, upstream, monkeypatch):
    started, release = Event(), Event()
    template = service.template

    def pause_worker(*args, **kwargs):
        started.set()
        assert release.wait(10)
        return template(*args, **kwargs)

    monkeypatch.setattr(service, "template", pause_worker)
    with workspace(Settings(tmp_path)) as client:
        try:
            first = submit(client, DRAFTS + "/template", CHOICE)
            assert started.wait(5)
            queued = submit(client, DRAFTS + "/batch/template", PAIR)
            assert client.get(queued).json()["status"] == "queued"
            cancelled = client.post(queued + "/cancel", json={}).json()
            assert cancelled["status"] == "cancelled" and cancelled["retryable"]
            assert not cancelled["result_available"] and not cancelled["draft_ids"]
            assert client.get(queued + "/result").status_code == 409
            path, key = queued + "/retry", str(uuid4())
            retry = submit(client, path, {}, key)
            assert retry != queued and submit(client, path, {}, key) == retry
            submit(client, path, {}, expected=409)
        finally:
            release.set()
        finished(client, first, "template")
        result = finished(client, retry, "template")
        assert result["completed"] == result["total"] == 2
        drafts = client.get(retry + "/result").json()["drafts"]
        assert [d["channel"] for d in drafts] == [t["channel"] for t in PAIR["targets"]]
        original = client.get(queued).json()
        assert not original["retryable"] and original["started_at"] is None
        assert [e["status"] for e in original["events"]] == ["queued", "cancelled"]
        assert len(client.get(JOBS).json()["jobs"]) == 3
        assert len(client.get(DRAFTS).json()["drafts"]) == 3
        assert not upstream["calls"]


def test_recovery_only_holds_unreceipted_sent_call(tmp_path, upstream, monkeypatch):
    settings = Settings(tmp_path, deepseek_key=KEY)
    # Stop at the first provider boundary without letting a worker finalize the job.
    provider = Mock(side_effect=RuntimeError("simulated process exit"))
    monkeypatch.setattr(provider_client, "complete", provider)
    engine = connect(tmp_path)
    try:
        migrate(engine)
        seed_examples(engine)
        with Session(engine, expire_on_commit=False) as db:
            items = service.prepare(db, 1, Batch.model_validate(PAIR), settings.target())
            job = Job(
                product_id=1,
                request_key=str(uuid4()),
                fingerprint="test",
                kind="writing",
                total=2,
                created_at=state.now(),
            )
            state.record(job, "queued", "等待执行")
            state.record(job, "running", "正在执行")
            db.add(job)
            db.commit()
            with pytest.raises(RuntimeError, match="simulated process exit"):
                service.generate(db, items, settings, job_id=job.id)
            assert job.sent == 1
            first, second = job.reserved_ids
            url = f"{JOBS}/{job.id}"
    finally:
        engine.dispose()

    with workspace(settings) as client:
        recovered = client.get(url).json()
        assert recovered["status"] == "interrupted" and recovered["finished_at"]
        assert not recovered["retryable"] and not recovered["result_available"]
        submit(client, url + "/retry", {}, expected=409)
        with Session(client.app.state.engine) as db:
            sent, unsent = db.get(DraftRun, first), db.get(DraftRun, second)
            assert sent.state == "failed" and sent.cost_micro == items[0].estimate
            assert unsent.state == "skipped" and unsent.cost_micro == 0
        usage = client.get(DRAFTS).json()["budget"]
        assert usage["today"] == usage["held"] == items[0].estimate > 0
    with workspace(settings) as client:
        assert client.get(url).json() == recovered
        assert len(client.get(JOBS).json()["jobs"]) == 1
        assert client.get(DRAFTS).json()["budget"] == usage
    assert provider.call_count == 1 and not upstream["calls"]


def test_restart_keeps_drafts_but_expires_unsaved_plan(tmp_path, upstream):
    settings = Settings(tmp_path, deepseek_key=KEY)
    pages = [planning.COVER, planning.PAGE]
    upstream["result"]["choices"][0]["message"]["content"] = json.dumps({"pages": pages})
    with workspace(settings) as client:
        draft = submit(client, DRAFTS + "/template", CHOICE)
        finished(client, draft, "template")
        saved = client.get(draft + "/result").json()
        body = {"ticket": planning.preview(client)["ticket"], "confirm_charge": True}
        path, key = planning.PLAN + "/confirm", str(uuid4())
        plan = submit(client, path, body, key)
        finished(client, plan, "plan")
        assert client.get(plan + "/result").json()["pages"] == pages
    with workspace(settings) as client:
        assert client.get(draft).json()["result_available"]
        assert client.get(draft + "/result").json() == saved
        expired = client.get(plan).json()
        assert expired["status"] == "succeeded" and not expired["result_available"]
        assert client.get(plan + "/result").status_code == 410
        assert client.get(planning.PLAN).json()["plan"] is None
        assert submit(client, path, body, key) == plan
        assert client.get(DRAFTS).json()["budget"]["today"] == 740
    assert len(upstream["calls"]) == 1
