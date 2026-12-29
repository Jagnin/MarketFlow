"""Manual statistics are private to each product, account and calendar day."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.accounts import service
from app.config import Settings
from app.main import create_app

BASE = "/api/products/1/accounts"
OTHER = "/api/products/2/accounts"
EDIT = BASE + "/1/edit"
ENTRIES = BASE + "/1/entries"
ACCOUNT = {"channel": "小红书", "name": "松页课堂"}
ENTRY = {
    "day": "2024-02-29",
    "followers": 120,
    "views": 780,
    "likes": 10,
    "comments": 2,
    "shares": 0,
}
NEW = ENTRY | {"previous": None}


def workspace(path):
    return TestClient(
        create_app(Settings(path)), base_url="http://127.0.0.1:8000", headers={"X-MarketFlow": "1"}
    )


@pytest.fixture
def client(tmp_path):
    with workspace(tmp_path) as c:
        created = c.post(BASE, json=ACCOUNT)
        assert created.status_code == 201
        assert created.json()["accounts"] == [ACCOUNT | {"id": 1, "archived": False, "entries": []}]
        yield c


def test_platforms_names_and_no_credentials(client):
    for channel in ("抖音", "B站", "微信公众号", "X"):
        assert client.post(BASE, json=ACCOUNT | {"channel": channel}).status_code == 201
    for fields in (
        {"name": "    "},
        {"name": "a" * 61},
        {"name": "bad\nname"},
        {"channel": "通用"},
        {"password": "forbidden-field"},
        {"cookie": "forbidden-field"},
    ):
        response = client.post(BASE, json=ACCOUNT | fields)
        assert response.status_code == 422
        assert "forbidden-field" not in response.text
    name = {"name": "  Pine  "}
    result = client.post(BASE, json=ACCOUNT | name).json()
    assert len(result["accounts"]) == 6
    assert result["accounts"][-1]["name"] == "Pine"
    assert client.post(BASE, json=ACCOUNT | {"name": "ＰＩＮＥ"}).status_code == 409
    assert client.post(EDIT, json={"name": "pine", "archived": True}).status_code == 409
    assert client.post(EDIT, json=ACCOUNT | {"archived": False}).status_code == 422
    assert client.get(BASE).json() == result


def test_product_boundary_and_independent_totals(client):
    unknown = "/api/products/999/accounts"
    assert client.get(unknown).status_code == 404
    assert client.post(unknown, json=ACCOUNT).status_code == 404
    assert client.get(OTHER).json()["accounts"] == []
    assert client.post(OTHER, json=ACCOUNT).status_code == 201
    assert client.post(OTHER + "/1/entries", json=NEW).status_code == 404
    archive = {"name": ACCOUNT["name"], "archived": True}
    assert client.post(OTHER + "/1/edit", json=archive).status_code == 404
    assert client.post(ENTRIES, json=NEW).status_code == 200
    (other,) = client.get(OTHER).json()["accounts"]
    assert other["entries"] == []
    assert client.post(BASE, json={**ACCOUNT, "name": "第二账号"}).status_code == 201
    updated = client.post(BASE + "/3/entries", json=NEW | {"views": 10})
    assert [a["entries"][0]["views"] for a in updated.json()["accounts"]] == [780, 10]


def test_archive_and_restore_preserve_history(client, tmp_path):
    client.post(ENTRIES, json=NEW)
    archive = {"name": "松页使用笔记", "archived": True}
    archived = client.post(EDIT, json=archive).json()
    assert archived["accounts"][0] == archive | {"id": 1, "channel": "小红书", "entries": [ENTRY]}
    assert client.post(BASE, json=ACCOUNT | {"name": archive["name"]}).status_code == 409
    assert client.post(ENTRIES, json=NEW | {"day": "2024-02-28"}).status_code == 409
    assert client.post(ENTRIES, json=NEW | {"previous": ENTRY, "likes": 2}).status_code == 409
    with workspace(tmp_path) as fresh:
        assert fresh.get(BASE).json() == archived
        assert fresh.post(EDIT, json=archive | {"archived": False}).status_code == 200
        result = fresh.post(ENTRIES, json=NEW | {"day": "2024-02-28"}).json()
        (account,) = result["accounts"]
        assert not account["archived"]
        assert account["entries"] == [ENTRY, ENTRY | {"day": "2024-02-28"}]


def test_canonical_day_and_strict_counts(client, monkeypatch):
    monkeypatch.setattr(service, "today", lambda: "2024-02-29")
    assert client.get(BASE).json()["today"] == "2024-02-29"
    for day in ("2024-03-01", "2023-02-29", "2024-2-01", "20240201", "2024-02-01T00:00:00"):
        assert client.post(ENTRIES, json=NEW | {"day": day}).status_code == 422
    for value in (-1, 0.5, 1.0, "25", True, None, 2**53):
        assert client.post(ENTRIES, json=NEW | {"likes": value}).status_code == 422
    assert client.post(ENTRIES, json=ENTRY).status_code == 422
    assert client.post(ENTRIES, json=NEW | {"token": "ignored"}).status_code == 422
    assert client.get(BASE).json()["accounts"][0]["entries"] == []
    assert client.post(ENTRIES, json=NEW).status_code == 200


def test_concurrent_corrections_do_not_overwrite_newer_data(client):
    assert client.post(ENTRIES, json=NEW).status_code == 200
    assert client.post(ENTRIES, json=NEW).status_code == 409
    assert (
        client.post(ENTRIES, json=NEW | {"day": "2024-02-28", "previous": ENTRY}).status_code == 409
    )
    original = NEW | {"previous": ENTRY}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda n: client.post(ENTRIES, json=original | {"likes": n}), [1, 2])
        )
    assert sorted(r.status_code for r in results) == [200, 409]
    (saved,) = client.get(BASE).json()["accounts"][0]["entries"]
    assert saved["likes"] in (1, 2)
    assert client.post(ENTRIES, json=original).status_code == 409
    corrected = client.post(ENTRIES, json=NEW | {"previous": saved, "views": 0}).json()
    assert corrected["accounts"][0]["entries"] == [ENTRY | {"views": 0}]
