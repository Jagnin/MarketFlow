"""A7–A8: recover a reviewed batch with no network or preloaded workspace."""

import socket
from unittest.mock import Mock

import httpx2
import test_library as library
import test_review as review
from test_writing import workspace

from app.config import Settings


def block_network(monkeypatch):
    blocked = Mock(side_effect=AssertionError("Unexpected network access"))
    connect = socket.socket.connect

    def local_connect(sock, address):
        # Windows can use a loopback socket pair to wake the asyncio event loop.
        if address[0] not in {"127.0.0.1", "::1"}:
            blocked(address)
        return connect(sock, address)

    monkeypatch.setattr(httpx2, "Client", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", local_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket.socket, "sendto", blocked)
    return blocked


def test_offline_batch_survives_restart(tmp_path, monkeypatch):
    blocked = block_network(monkeypatch)
    original = "# 手册\n\n断网时可以在本机记笔记。"
    updated = "# 手册\n\n断网时还可以整理标签。"
    reason = "请补充本机存储的限制"
    with workspace(Settings(tmp_path, demo=False)) as client:
        docs = library.product(client, "离线笔记")
        base = docs.removesuffix("/documents")
        first = library.upload(client, docs, original.encode()).json()
        versions = f"{docs}/{first['document_id']}/versions"
        batch = review.BATCH | first | {"blocks": [1]}
        result = client.post(base + "/drafts/batch/template", json=batch)
        assert result.status_code == 201, result.text
        drafts = result.json()["drafts"]
        assert len(drafts) == 2
        assert all(d["model"] == "mock" and d["cost_micro"] == 0 for d in drafts)
        paths = {d["channel"]: f"{base}/review/{d['id']}" for d in drafts}
        article, post = paths["微信公众号"], paths["小红书"]

        for path in (article, post):
            assert review.decision(client, "submit", path=path).status_code == 200
        approved = review.decision(client, "approve", path=article).json()
        assert approved["card"]["status"] == "approved"
        returned = review.decision(client, "return", reason, post).json()
        assert returned["card"]["reason"] == reason
        approval = review.expected(client, article)
        exported = client.post(article + "/export", json=approval).json()
        content = exported["content"].encode()
        assert content == approved["history"][0]["body"].encode()
        assert library.upload(client, versions, updated.encode()).json()["number"] == 2
        saved = {path: client.get(path).json() for path in (article, post)}

    with workspace(Settings(tmp_path, demo=False)) as fresh:
        assert fresh.get("/api/products").json()[0]["name"] == "离线笔记"
        assert not fresh.get(base + "/drafts").json()["enabled"]
        assert fresh.get(versions + "/1").json()["markdown"] == original
        assert fresh.get(versions + "/2").json()["markdown"] == updated
        for path, manuscript in saved.items():
            restored = fresh.get(path).json()
            assert restored == manuscript
            snapshot = restored["history"][0]
            assert snapshot["document_id"] == first["document_id"]
            assert snapshot["number"] == 1 and snapshot["latest"] == 2
            assert snapshot["excerpts"] == [{"line": 3, "text": "断网时可以在本机记笔记。"}]
        assert saved[article]["card"]["status"] == "approved"
        assert saved[post]["card"]["status"] == "draft"
        assert saved[post]["card"]["reason"] == reason
        recovered = fresh.post(article + "/export", json=approval).json()
        assert recovered["filename"] == exported["filename"]
        assert recovered["content"].encode() == content
        assert fresh.post(post + "/export", json=review.expected(fresh, post)).status_code == 403
    blocked.assert_not_called()
