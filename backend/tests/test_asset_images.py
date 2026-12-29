"""All tests use a temporary SQLite workspace and in-memory image fixtures."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
import test_series as series
from PIL import Image
from sqlalchemy import event, func, select
from test_covers import BASE, CHOICE, ONE, START, approve, attach, expected, local, pixels

from app.assets.images import PAGE_SIZE
from app.assets.models import AssetItem
from app.review.models import CoverAsset

IMAGES = BASE + "/assets/images"
OTHER = "/api/products/2/assets/images"
REMOVE = {"confirmed": True, "version": 1}
USE = START | {"version": 1, "run_id": 1, "position": 1}


@pytest.fixture
def client(tmp_path):
    with local(tmp_path) as c:
        assert c.post(BASE + "/drafts/template", json=CHOICE).status_code == 201
        yield c


def upload(client, content, name="松页", category="演示", url=IMAGES):
    return client.post(
        url,
        data={"name": name, "category": category},
        files={"file": ("private-source.png", content, "image/png")},
    )


def totals(client):
    with client.app.state.engine.connect() as connection:
        return tuple(
            connection.scalar(select(func.count()).select_from(t)) for t in (CoverAsset, AssetItem)
        )


def test_import_preview_edit_search_filter_and_delete(client):
    image = pixels("JPEG", "gold", (900, 600))
    result = upload(client, image, "  一张 100% 的图  ", "  百科  ")
    assert result.status_code == 201, result.text
    row = result.json()
    assert row["name"] == "一张 100% 的图" and row["category"] == "百科"
    assert not row["used"] and row["references"] == [] and "asset_id" not in row
    assert "private-source" not in result.text
    path = IMAGES + "/" + str(row["id"])
    assert upload(client, image, "重复文件").status_code == 409
    assert upload(client, pixels("WEBP"), category="").status_code == 201
    assert totals(client) == (2, 2)
    assert client.get(path + "/preview").content == image
    thumb = client.get(path + "/preview?thumbnail=true")
    assert thumb.headers["cache-control"] == "no-store"
    assert thumb.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(thumb.content)) as opened:
        assert opened.size == (420, 280)
    for params in (
        {"category": "百科"},
        {"q": "百科"},
        {"q": "%"},
        {"q": "#" + str(row["id"])},
        {"usage": "unused", "category": ""},
    ):
        listing = client.get(IMAGES, params=params).json()
        assert listing["matches"] == 1 and listing["unused"] == 2 and listing["total"] == 2
    assert client.get(IMAGES + "?kind=typeset").json()["matches"] == 0
    edit = {"name": "新标题", "category": "课堂", "version": 1}
    assert client.post(path + "/edit", json=edit).json()["version"] == 2
    assert client.get(path).json()["category"] == "课堂"
    for endpoint, body in (("/edit", edit), ("/delete", REMOVE), ("/reuse", USE)):
        assert client.post(path + endpoint, json=body).status_code == 409
    confirmed = REMOVE | {"version": 2}
    assert client.post(path + "/delete", json=confirmed | {"confirmed": False}).status_code == 422
    assert client.post(path + "/delete", json=confirmed).status_code == 204
    assert totals(client) == (1, 1)
    assert client.get(path + "/preview").status_code == 404
    assert client.post(path + "/delete", json=confirmed).status_code == 404


def test_cross_product_guards_and_input_validation(client):
    assert client.post("/api/products/2/drafts/template", json=CHOICE).status_code != 201
    image = pixels()
    assert upload(client, image).status_code == 201
    assert upload(client, image, url=OTHER).status_code == 201
    assert client.get(OTHER).json()["total"] == 1
    assert client.get(OTHER + "/1").status_code == 404
    assert client.get(OTHER + "/1/preview").status_code == 404
    assert client.get(OTHER + "/1/preview?thumbnail=true").status_code == 404
    assert client.post(OTHER + "/1/delete", json=REMOVE).status_code == 404
    assert (
        client.post(OTHER + "/1/edit", json={"name": "A", "category": "", "version": 1}).status_code
        == 404
    )
    assert client.post(IMAGES + "/2/reuse", json=USE).status_code == 404
    assert client.post(OTHER + "/2/reuse", json=USE).status_code == 404
    assert upload(client, b"not-a-real-image").status_code == 422
    for name in ["   ", "a" * 81, "a\x1fb"]:
        assert upload(client, pixels(color="blue"), name=name).status_code == 422
    assert upload(client, pixels(color="red"), category="b" * 25).status_code == 422
    assert client.get(IMAGES + "?usage=malformed").status_code == 422
    assert totals(client) == (2, 2)


def test_reuse_is_an_immutable_reference_with_fresh_review(client):
    before = approve(client)
    image = pixels()
    path = IMAGES + "/1"
    assert upload(client, image).status_code == 201
    assert client.post(path + "/reuse", json=USE).status_code == 409
    res = client.post(path + "/reuse", json=USE | before)
    assert res.status_code == 200, res.text
    assert res.json()["card"]["status"] == "draft"
    assert client.post(ONE + "/cover/export", json=expected(client)).status_code == 403
    assert client.post(path + "/reuse", json=USE | expected(client)).status_code == 409
    assert client.post(ONE + "/cover/remove", json=expected(client)).status_code == 200
    assert client.post(BASE + "/drafts/template", json=CHOICE).status_code == 201
    assert client.post(path + "/reuse", json=USE | {"run_id": 2}).status_code == 200
    assert totals(client) == (1, 1)
    info = client.get(path).json()
    assert info["used"]
    assert [(r["run_id"], r["revision"], r["current"]) for r in info["references"]] == [
        (2, 2, True),
        (1, 2, False),
    ]
    assert client.get(ONE + "/versions/2/cover").content == image
    assert client.post(path + "/delete", json=REMOVE).status_code == 409
    assert client.get(IMAGES + "?usage=unused").json()["matches"] == 0


def test_history_keys_are_local_to_one_manuscript_and_cannot_authorize_reuse(client):
    foreign = upload(client, pixels(color="red"), url=OTHER).json()
    own = upload(client, pixels(color="blue")).json()
    assert client.post(IMAGES + f"/{foreign['id']}/reuse", json=USE).status_code == 404
    assert client.get("/api/products/2/review/1").status_code == 404
    assert attach(client, pixels()).is_success
    reuse = IMAGES + f"/{own['id']}/reuse"
    assert client.post(reuse, json=USE | expected(client)).is_success
    assert client.post(ONE + "/cover/remove", json=expected(client)).is_success
    result = client.post(reuse, json=USE | expected(client))
    assert result.is_success and "asset_id" not in result.text
    assert "private-source.png" not in result.text
    assert [v["cover"]["image_key"] if v["cover"] else None for v in result.json()["history"]] == [
        2,
        None,
        2,
        1,
        None,
    ]
    assert client.post(BASE + "/drafts/template", json=CHOICE).status_code == 201
    second = client.post(reuse, json=USE | {"run_id": 2}).json()
    assert second["history"][0]["cover"]["image_key"] == 1
    assert client.post(reuse, json=USE | {"image_key": 1}).status_code == 422


def test_concurrent_remove_and_reuse_can_never_both_commit(client):
    assert upload(client, pixels()).status_code == 201
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(client.post, IMAGES + "/1/delete", json=REMOVE)
        b = pool.submit(client.post, IMAGES + "/1/reuse", json=USE)
    outcome = a.result().status_code, b.result().status_code
    assert outcome in {(204, 404), (409, 200)}
    assert totals(client) == ((0, 0) if outcome[0] == 204 else (1, 1))
    if outcome[0] == 204:
        assert upload(client, pixels(color="pink")).json()["id"] != 1
        assert client.post(IMAGES + "/1/delete", json=REMOVE).status_code == 404


def test_gallery_pagination_never_fetches_image_blobs(client):
    assert attach(client, pixels()).status_code == 200
    for i in range(PAGE_SIZE):
        assert upload(client, pixels(color=(i, 23, 32)), str(i)).status_code == 201
    statements = []
    engine = client.app.state.engine

    def record(_conn, _cursor, statement, *_):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        page = client.get(IMAGES + "?page=100").json()
        assert page["page"] == page["pages"] == 2
        assert len(page["items"]) == 1 and page["items"][0]["used"]
        assert page["unused"] == PAGE_SIZE
        assert client.get(IMAGES + "/1").json()["references"][0]["position"] == 1
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert "cover_assets.data" not in " ".join(statements)


def test_series_images_and_sources_cannot_be_deleted_after_removal(client):
    assert series.adopt(client).is_success
    for _ in range(2):
        assert client.post(ONE + "/cover/remove", json=expected(client)).is_success
    assert client.get(IMAGES + "?kind=typeset").json()["matches"] == 2
    assert client.get(IMAGES + "?kind=plain").json()["matches"] == 2
    rows = client.get(IMAGES + "?usage=used").json()["items"]
    assert len(rows) == 4
    for item in rows:
        path = IMAGES + "/" + str(item["id"])
        info = client.get(path).json()
        assert info["references"]
        for ref in info["references"]:
            assert not ref["current"]
            assert ref["original"] != item["typeset"]
        assert client.post(path + "/delete", json=REMOVE).status_code == 409
    assert totals(client) == (4, 4)
