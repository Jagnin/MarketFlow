"""Run real, isolated restart/rollback drills. Never open a developer workspace."""

import shutil
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy.orm import Session
from test_backup import previous_schema
from test_library import BASE, product, workspace
from test_library import client as client

from app.backup import backup, verify
from app.jobs.models import Job
from app.system import backup_files as files
from app.system import recovery

URL = "/api/settings/backups"
CONFIRM = {"confirmed": True}
PLAN = CONFIRM | {"hour": 20, "keep": 5, "enabled": True}


def names(c):
    return {p["name"] for p in c.get(BASE).json()}


def selection(c):
    made = c.post(URL, json=CONFIRM)
    assert made.status_code == 201
    return CONFIRM | {"name": made.json()["name"]}


def test_restore_restart_and_undo(tmp_path):
    with workspace(tmp_path) as c:
        product(c, "旧资料")
        body = selection(c)
        product(c, "新增稿件")
        old = c.get(BASE).headers["x-marketflow-session"]
        assert c.post(URL + "/schedule", json=PLAN).is_success
        response = c.post(URL + "/restore", json=body)
        assert response.json()["pending"] == body["name"]
        assert str(tmp_path) not in response.text and "digest" not in response.text
        with workspace(tmp_path) as peer:
            assert names(peer) == {"旧资料", "新增稿件"}
            assert peer.post(BASE, json={"name": "中途写入"}).status_code == 409
            assert peer.post(URL + "/restore", json=body).status_code == 409
            assert peer.post(URL + "/verify", json={"name": body["name"]}).is_success
    with workspace(tmp_path) as c:
        status = c.get(URL + "/status").json()
        assert status["pending"] is None and status["result"]["success"]
        assert status["schedule"]["enabled"] and status["schedule"]["keep"] == 5
        assert names(c) == {"旧资料"}
        stale = c.post(BASE, json={"name": "旧窗口"}, headers={"X-MarketFlow-Session": old})
        assert stale.status_code == 409
        (safety,) = c.get(URL + "?kind=pre-restore").json()["items"]
        assert verify(tmp_path / "backups" / safety["name"])
        product(c, "恢复后新增")
    with workspace(tmp_path) as c:
        assert names(c) == {"旧资料", "恢复后新增"}
        assert c.post(URL + "/restore", json=CONFIRM | {"name": safety["name"]}).is_success
    with workspace(tmp_path) as c:
        assert names(c) == {"旧资料", "新增稿件"}
        assert c.get(URL + "?kind=pre-restore").json()["total"] == 2


def test_cancel_is_bound_to_exact_file_and_works_after_file_removed(tmp_path):
    with workspace(tmp_path) as c:
        current = selection(c)
        other = selection(c)
        assert c.post(URL + "/restore", json=current).is_success
        (tmp_path / "backups" / current["name"]).unlink()
        assert c.post(URL + "/cancel", json=other).status_code == 409
        assert c.post(URL + "/cancel", json=current | {"confirmed": False}).status_code == 403
        assert c.post(URL + "/cancel", json=current).json()["pending"] is None
        product(c, "保留")
    with workspace(tmp_path) as c:
        assert names(c) == {"保留"}
        assert c.get(URL + "/status").json()["result"] is None


def test_strict_selection_and_explicit_confirmation(client, tmp_path):
    body = selection(client)
    for action, data in [("restore", body), ("schedule", PLAN)]:
        url = f"{URL}/{action}"
        for extra in ({"path": "other"}, {"confirmed": 1}):
            assert client.post(url, json=data | extra).status_code == 422
        assert client.post(url, json=data | {"confirmed": False}).status_code == 403
        assert client.post(url, json=data, headers={"X-MarketFlow": ""}).status_code == 403
    for change in ({"hour": 24}, {"hour": "0"}, {"keep": 0}, {"keep": 31}, {"enabled": 1}):
        assert client.post(URL + "/schedule", json=PLAN | change).status_code == 422
    for bad in ("../" + body["name"], "marketflow.sqlite3"):
        assert client.post(URL + "/restore", json=body | {"name": bad}).status_code == 404
    source = tmp_path / "backups" / body["name"]
    source.write_bytes(b"private details")
    result = client.post(URL + "/restore", json=body)
    assert result.status_code == 422 and "private" not in result.text
    assert not (tmp_path / files.RESTORE_STATE).exists()


def test_backup_filter_and_page(client, tmp_path):
    path = tmp_path / "backups"
    path.mkdir()
    for i in range(21):
        (path / f"marketflow-auto-20261230T10{i:02d}00Z-000000000000.sqlite3").touch()
    selection(client)
    assert client.get(URL + "?kind=manual").json()["total"] == 1
    page = client.get(URL + "?kind=auto&offset=20").json()
    assert page["total"] == 21 and len(page["items"]) == 1
    assert "T100000Z" in page["items"][0]["name"]
    assert client.get(URL + "?kind=other").status_code == 422
    assert client.get(URL + "?offset=-1").status_code == 422


@pytest.mark.parametrize(
    "fault", ["missing", "substitution", "disk", "upgrade", "linked", "sidecar"]
)
def test_cannot_replace_original_on_failure(tmp_path, monkeypatch, fault):
    with workspace(tmp_path) as c:
        body = selection(c)
        product(c, "保留原库")
        replacement = backup(tmp_path)
        assert c.post(URL + "/restore", json=body).is_success
    source = tmp_path / "backups" / body["name"]

    def fail(*args, **kwargs):
        raise OSError("private error")

    if fault == "missing":
        source.unlink()
    elif fault == "substitution":
        shutil.copyfile(replacement, source)  # Valid MarketFlow DB, not the approved bytes.
    elif fault == "linked":
        (tmp_path / "linked").hardlink_to(source)
    elif fault == "sidecar":
        source.with_name(source.name + "-wal").touch()
    elif fault == "disk":
        monkeypatch.setattr(recovery, "backup", fail)
    elif fault == "upgrade":
        monkeypatch.setattr(recovery, "migrate", fail)
    with workspace(tmp_path) as c:
        result = c.get(URL + "/status").json()
        assert not result["result"]["success"] and result["pending"] is None
        assert "private" not in str(result)
        assert names(c) == {"保留原库"}
        product(c, "失败后编辑")
    with workspace(tmp_path) as c:
        assert names(c) == {"保留原库", "失败后编辑"}


def test_restore_upgrades_private_copy_of_historical_schema(tmp_path):
    previous_schema(tmp_path)
    with workspace(tmp_path) as c:
        (old,) = c.get(URL + "?kind=pre-upgrade").json()["items"]
        product(c, "后来新增")
        assert c.post(URL + "/restore", json=CONFIRM | {"name": old["name"]}).is_success
    with workspace(tmp_path) as c:
        assert c.get(URL + "/status").json()["result"]["success"]
        assert names(c) == {"旧产品"}
        assert verify(tmp_path / "backups" / old["name"]) == "0010_planning"


def test_interrupted_result_cannot_replay(tmp_path, monkeypatch):
    with workspace(tmp_path) as c:
        body = selection(c)
        product(c, "待恢复")
        assert c.post(URL + "/restore", json=body).is_success

    def interrupt(folder, path, data):
        if data["phase"] == "applied":
            raise OSError("simulated crash")
        files.save_state(folder, path, data)

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "save_state", interrupt)
        with workspace(tmp_path) as c:
            assert not names(c)
            assert "未能确认" in c.get(URL + "/status").json()["result"]["message"]
            product(c, "保留新编辑")
    with workspace(tmp_path) as c:
        assert names(c) == {"保留新编辑"}


def test_restore_and_write_requests_cannot_overlap(client, monkeypatch):
    body = selection(client)
    started, proceed = Event(), Event()
    queue = recovery.queue

    def wait(*args):
        started.set()
        assert proceed.wait(5)
        queue(*args)

    monkeypatch.setattr(recovery, "queue", wait)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, URL + "/restore", json=body)
        try:
            assert started.wait(5)
            assert client.post(BASE, json={"name": "写入冲突"}).status_code == 409
        finally:
            proceed.set()
        assert future.result(timeout=5).is_success


def test_queued_work_blocks_restore(client):
    product(client)
    body = selection(client)
    with Session(client.app.state.engine) as db:
        db.add(
            Job(
                product_id=1,
                request_key="test",
                fingerprint="test",
                kind="template",
                status="queued",
                message="测试排队",
                total=1,
                created_at="2026-12-01T00:00:00Z",
                events=[],
                draft_ids=[],
            )
        )
        db.commit()
    rejected = client.post(URL + "/restore", json=body)
    assert rejected.status_code == 409 and "后台任务" in rejected.text
    assert client.get(URL + "/status").json()["pending"] is None
    product(client, "继续编辑")
