"""Only an explicitly approved current revision can be exported."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import ROOT, Settings
from app.db import connect
from app.library.demo import seed_examples
from app.main import create_app

BASE = "/api/products/1"
REVIEW = BASE + "/review"
ITEM = REVIEW + "/1"
OTHER = "/api/products/2/review/1"
REFERENCE = {"document_id": 3, "number": 1, "blocks": [3]}
BATCH = {
    **REFERENCE,
    "topic": "断网写笔记",
    "audience": "大学生",
    "targets": [{"channel": "小红书", "kind": "短帖"}, {"channel": "微信公众号", "kind": "短文"}],
}
CONTENT = {
    "title": "笔记整理",
    "body": "可以离线记录。",
    "kind": "短文",
    "audience": "学生",
    "channel": "微信公众号",
}


def workspace(path):
    return TestClient(
        create_app(Settings(path)), base_url="http://127.0.0.1:8000", headers={"X-MarketFlow": "1"}
    )


def test_upgrade_keeps_original_and_excludes_unsuccessful_runs(tmp_path):
    """Start with a real pre-review schema, including a gap in the draft IDs."""
    engine = connect(tmp_path)
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend/migrations").replace("%", "%%"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0002_drafts")
    seed_examples(engine)
    brief = {
        "topic": "课堂离线记录",
        "product": "松页笔记",
        "channel": "通用",
        "kind": "短帖",
        "audience": "大学生",
        "excerpts": [{"line": 7, "text": "断网时可以新建和编辑本机笔记。笔记保存在当前设备上。"}],
    }
    original = "离线记录\n\n记录只保存在本机。"
    with engine.begin() as connection:
        for state in ("failed", "pending", "draft"):
            connection.execute(
                text("""
                    INSERT INTO draft_runs
                        (version_id, created_at, model, state, brief, body, cost_micro)
                    SELECT id, '2026-01-01T12:00:00+08:00', 'mock', :state, :brief, :body, 0
                    FROM versions WHERE document_id=3 AND number=2
                """),
                dict(
                    state=state,
                    brief=json.dumps(brief),
                    body=original if state == "draft" else None,
                ),
            )
    engine.dispose()
    with workspace(tmp_path) as client:
        (card,) = client.get(REVIEW).json()["cards"]
        assert card["id"] == card["topic_id"] == 3
        assert card["status"] == "draft"
        path = REVIEW + "/3"
        (version,) = client.get(path).json()["history"]
        assert version["revision"] == 1 and version["events"] == []
        assert version["body"] == original
        assert version["number"] == 2 and version["excerpts"] == brief["excerpts"]
        assert client.post(path + "/export", json=expected(client, path)).status_code == 403


@pytest.fixture
def client(tmp_path):
    with workspace(tmp_path) as c:
        response = c.post(BASE + "/drafts/batch/template", json=BATCH)
        assert response.status_code == 201, response.text
        yield c


def expected(c, path=ITEM):
    card = c.get(path).json()["card"]
    return {"revision": card["revision"], "event_id": card["event_id"]}


def decision(c, action, reason="", path=ITEM):
    return c.post(
        path + "/decision", json={**expected(c, path), "action": action, "reason": reason}
    )


def approve(c):
    assert decision(c, "submit").json()["card"]["status"] == "pending"
    assert decision(c, "approve").json()["card"]["status"] == "approved"
    return expected(c)


def test_separate_approvals_and_return(client, tmp_path):
    board = client.get(REVIEW).json()
    assert len(board["cards"]) == 2
    assert {card["topic_id"] for card in board["cards"]} == {1}
    assert {card["channel"] for card in board["cards"]} == {"小红书", "微信公众号"}
    assert board["estimated_micro"] == 0
    assert len(client.get(ITEM).json()["related"]) == 2
    assert decision(client, "approve").status_code == 409
    assert client.post(ITEM + "/export", json=expected(client)).status_code == 403
    ok = approve(client)
    assert decision(client, "submit").status_code == 409
    second = REVIEW + "/2"
    decision(client, "submit", path=second)
    assert client.post(second + "/export", json=expected(client, second)).status_code == 403
    assert decision(client, "return", "   ", second).status_code == 422
    returned = decision(client, "return", "补上使用边界", second).json()
    assert returned["card"]["status"] == "draft"
    assert returned["card"]["reason"] == "补上使用边界"
    with workspace(tmp_path) as fresh:
        exported = fresh.post(ITEM + "/export", json=ok).json()
        assert exported["filename"].endswith(".txt")
        assert exported["content"] == fresh.get(ITEM).json()["history"][0]["body"]
        assert "补上使用边界" in fresh.get(second).text
        assert fresh.post(second + "/export", json=expected(fresh, second)).status_code == 403


def test_revision_invalidation_and_exact_export(client):
    first = approve(client)
    assert client.post(ITEM + "/export", json=first | {"body": "替换正文"}).status_code == 422
    edit = client.post(ITEM + "/edit", json=first | CONTENT).json()
    assert edit["card"]["status"] == "draft"
    assert edit["card"]["revision"] == 2
    assert edit["history"][1]["events"][-1]["action"] == "approve"
    assert client.post(ITEM + "/edit", json=first | CONTENT).status_code == 409
    assert client.post(ITEM + "/export", json=first).status_code == 409
    assert client.post(ITEM + "/export", json=expected(client)).status_code == 403
    again = approve(client)
    assert client.post(ITEM + "/edit", json=again | CONTENT).status_code == 409
    output = client.post(ITEM + "/export", json=again).json()
    assert output == {"filename": "marketflow-1-v2.md", "content": "# 笔记整理\n\n可以离线记录。"}
    assert client.post(ITEM + "/export", json=first).status_code == 409
    assert client.get(REVIEW + "/2").json()["card"]["revision"] == 1


def test_manual_source_refresh_requires_review(client):
    ok = approve(client)
    version = BASE + "/documents/3/versions"
    assert client.post(version, files={"file": ("new.md", b"# New\n\nupdated")}).status_code == 201
    before = client.get(ITEM).json()
    assert before["card"]["number"] == 1 and before["card"]["latest"] == 3
    assert client.post(ITEM + "/export", json=ok).status_code == 200
    fields = {k: before["history"][0][k] for k in CONTENT}
    response = client.post(
        ITEM + "/edit", json=ok | fields | {"reference": dict(REFERENCE, number=3, blocks=[1])}
    )
    assert response.status_code == 200
    new = response.json()
    assert new["history"][0]["excerpts"] == [{"line": 3, "text": "updated"}]
    assert new["history"][1] == before["history"][0]
    assert new["card"]["status"] == "draft"
    assert client.post(ITEM + "/export", json=ok).status_code == 409
    assert client.get(REVIEW + "/2").json()["card"]["number"] == 1


def test_product_and_validation(client):
    check = expected(client)
    assert client.get(OTHER).status_code == 404
    assert not client.get("/api/products/2/review").json()["cards"]
    for endpoint, payload in [
        ("edit", CONTENT),
        ("decision", {"action": "submit"}),
        ("export", {}),
    ]:
        assert client.post(OTHER + "/" + endpoint, json=check | payload).status_code == 404
    assert (
        client.post(
            ITEM + "/edit", json=check | CONTENT | {"reference": dict(REFERENCE, document_id=4)}
        ).status_code
        == 404
    )
    for fields in [
        {"body": " "},
        {"title": "a\nb"},
        {"kind": "other"},
        {"status": "approved"},
        {"audience": "  "},
    ]:
        assert client.post(ITEM + "/edit", json=check | CONTENT | fields).status_code == 422
    assert expected(client) == check


def test_only_one_pending_decision_wins(client):
    decision(client, "submit")
    original = expected(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(
            pool.map(
                lambda payload: client.post(ITEM + "/decision", json=original | payload),
                [{"action": "return", "reason": "修改"}, {"action": "approve"}],
            )
        )
    assert sorted(r.status_code for r in attempts) == [200, 409]
    if client.get(ITEM).json()["card"]["status"] == "draft":
        decision(client, "submit")
    assert client.post(ITEM + "/decision", json=original | {"action": "approve"}).status_code == 409


def test_edit_pending_and_stale_approval(client):
    decision(client, "submit")
    pending = expected(client)
    assert client.post(ITEM + "/edit", json=pending | CONTENT).json()["card"]["status"] == "draft"
    assert client.post(ITEM + "/decision", json=pending | {"action": "approve"}).status_code == 409


@pytest.mark.parametrize("targets", [[], BATCH["targets"][:1], BATCH["targets"] * 2])
def test_invalid_batch(client, targets):
    assert (
        client.post(BASE + "/drafts/batch/template", json=dict(BATCH, targets=targets)).status_code
        == 422
    )
    assert len(client.get(REVIEW).json()["cards"]) == 2
