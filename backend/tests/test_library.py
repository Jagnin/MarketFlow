from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.library.markdown import MAX_BYTES
from app.main import create_app

BASE = "/api/products"
LOCAL = "http://127.0.0.1:8000"


def workspace(path: Path, *, demo: bool = False):
    return TestClient(
        create_app(Settings(path, demo=demo)),
        base_url=LOCAL,
        headers={"X-MarketFlow": "1"},
    )


@pytest.fixture
def client(tmp_path):
    with workspace(tmp_path) as c:
        yield c


def product(c, name="测试产品"):
    response = c.post(BASE, json={"name": name})
    assert response.status_code == 201
    return f"{BASE}/{response.json()['id']}/documents"


def upload(c, path, body=b"# Hello", name="guide.md", source="测试手册"):
    return c.post(path, files={"file": (name, body, "text/markdown")}, data={"source": source})


def test_schema_matches_migration(client):
    with client.app.state.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert not compare_metadata(MigrationContext.configure(conn), Base.metadata)


def test_names(client):
    product(client, " Test ")
    assert client.get(BASE).json()[0]["name"] == "Test"
    assert client.post(BASE, json={"name": "test"}).status_code == 409
    for bad in ["", "  ", "a" * 61, "x\x00y"]:
        assert client.post(BASE, json={"name": bad}).status_code == 422


def test_products_never_share_a_document(client):
    a, b = product(client, "甲"), product(client, "乙")
    first = upload(client, a).json()["document_id"]
    other = upload(client, b, b"# B").json()["document_id"]
    assert first != other
    assert client.get(f"{a}/{other}/versions/1").status_code == 404
    assert upload(client, f"{b}/{first}/versions", b"# A2").status_code == 404
    assert client.get(b).json()[0]["versions"][0]["title"] == "B"
    assert len(client.get(a).json()) == 1
    assert upload(client, f"{BASE}/99/documents").status_code == 404


def test_immutable_versions_and_duplicate_detection(tmp_path):
    with workspace(tmp_path) as c:
        docs = product(c)
        original = "# 说明\r\n\r\n## 功能\r\n离线编辑"
        first = upload(c, docs, original.encode("utf-8-sig"), "介绍.md").json()
        versions = f"{docs}/{first['document_id']}/versions"
        assert upload(c, docs, b"# Other", "介绍.MD").status_code == 409
        assert upload(c, docs, original.replace("\r", "").encode(), "copy.md").status_code == 409
        assert upload(c, versions, b"# New", "new.md", "修订文档").json()["number"] == 2
        assert upload(c, versions, original.encode()).status_code == 409
    with workspace(tmp_path) as c:
        detail = c.get(f"{versions}/1").json()
        assert detail["markdown"] == original
        assert detail["blocks"][-1] == {"kind": "p", "text": "离线编辑", "line": 4}
        assert c.get(f"{versions}/2").json()["markdown"] == "# New"
        doc = c.get(docs).json()[0]
        assert doc["name"] == "介绍.md"
        assert [v["source"] for v in doc["versions"]] == ["修订文档", "测试手册"]
        assert doc["versions"][0]["filename"] == "new.md"
        assert "markdown" not in doc["versions"][0]


@pytest.mark.parametrize(
    ("file", "data", "expected"),
    [
        ("empty.md", b"   \n", 422),
        ("bad.md", b"\xff\xff", 422),
        ("bad.md", b"\x00abc", 422),
        ("bad.md.exe", b"# test", 422),
        ("../foo.md", b"# test", 422),
        ("oversize.md", b"x" * (MAX_BYTES + 1), 413),
        ("larger.md", b"x" * (MAX_BYTES * 2), 413),
    ],
)
def test_invalid_never_creates_a_document(client, file, data, expected):
    docs = product(client)
    assert upload(client, docs, data, file).status_code == expected
    assert client.get(docs).json() == []


def test_largest_allowed_file(client):
    assert upload(client, product(client), b"a" * MAX_BYTES).status_code == 201


def test_preview_is_data_only(client):
    docs = product(client)
    data = b"# Title\n\n![img](https://example.invalid/x)\n<script>alert(1)</script>\n\n```md\n# not a heading\n```"
    result = upload(client, docs, data).json()
    res = client.get(f"{docs}/{result['document_id']}/versions/1")
    assert res.json()["markdown"] == data.decode()
    assert [b["kind"] for b in res.json()["blocks"]] == ["h1", "p", "code"]
    assert res.headers["cache-control"] == "no-store"


def test_simultaneous_versions_have_distinct_numbers(client):
    docs = product(client)
    path = f"{docs}/{upload(client, docs).json()['document_id']}/versions"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda value: upload(client, path, value), [b"A", b"B"]))
    assert sorted(r.json()["number"] for r in results) == [2, 3]


def test_local_only(client):
    assert client.get(BASE, headers={"host": "example.invalid"}).status_code == 400
    assert client.get(BASE, headers={"origin": "https://example.invalid"}).status_code == 403
    for headers in [{"X-MarketFlow": "0"}, {"Sec-Fetch-Site": "cross-site"}, {"origin": "null"}]:
        assert client.post(BASE, json={"name": "No"}, headers=headers).status_code == 403
    assert client.get(BASE).json() == []


def test_seed_is_idempotent(tmp_path):
    for _ in range(2):
        with workspace(tmp_path, demo=True) as c:
            assert [p["name"] for p in c.get(BASE).json()] == ["松页笔记", "晴格清单"]
            docs = c.get(f"{BASE}/1/documents").json()
            assert len(docs) == 3
            assert [v["number"] for v in docs[0]["versions"]] == [2, 1]
