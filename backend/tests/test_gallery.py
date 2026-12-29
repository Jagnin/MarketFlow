"""Exercise Xiaohongshu galleries using temporary databases and synthetic images only."""

import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from zipfile import ZipFile

import pytest
import test_covers as sample
import test_lettering as lettering
import test_publishing as desk
import test_xhs_assistant as xhs
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select

from app.art import engine
from app.config import ROOT
from app.review import covers
from app.review.models import CoverAsset

ONE = sample.ONE
BATCH = ONE + "/cover/batch"
ORDER = ONE + "/cover/order"
REMOVE = ONE + "/cover/remove"
EXPORT = ONE + "/cover/export"
TYPESET = ONE + "/cover/typeset"
RESTORE = ONE + "/cover/restore"
DECISION = ONE + "/decision"
RED = sample.pixels(color="red")
BLUE = sample.pixels("JPEG", "blue")
GOLD = sample.pixels("WEBP", "gold")


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as c:
        assert c.post(sample.BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        yield c


def batch(client, *images, state=None, path=BATCH):
    return client.post(
        path,
        data=state or sample.expected(client),
        files=[("files", ("local-photo.png", image)) for image in images],
    )


def change(client, path, **data):
    return client.post(path, json=sample.expected(client) | data)


def set_photo(client, image, position):
    return client.post(
        ONE + "/cover",
        params={"position": position},
        data=sample.expected(client),
        files={"file": ("local-photo.png", image)},
    )


def approve(client, positions):
    assert change(client, DECISION, action="submit").is_success
    approved = change(client, DECISION, action="approve", checked_images=positions)
    assert approved.is_success
    return sample.expected(client)


def photo(client, revision, position, original=False):
    result = client.get(
        f"{ONE}/versions/{revision}/cover", params={"position": position, "original": original}
    )
    assert result.status_code == 200
    return result.content


def asset_count(client):
    with client.app.state.engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(CoverAsset))


def test_history_distinguishes_same_dimensions_reordering_and_text_edits(client, tmp_path):
    attached = batch(client, RED, BLUE).json()
    assert [i["image_key"] for i in attached["history"][0]["images"]] == [1, 2]
    reordered = change(client, ORDER, order=[2, 1]).json()
    assert reordered["history"][0]["cover"]["image_key"] == 2
    replacement = sample.pixels(color="green")
    replaced = set_photo(client, replacement, 2).json()
    new, old = (v["images"][1] for v in replaced["history"][:2])
    assert all(old[k] == new[k] for k in ("mime", "width", "height", "origin", "layout"))
    assert old["image_key"] == 1 and new["image_key"] == 3
    xhs.edit(client)
    with sample.local(tmp_path) as fresh:
        history = fresh.get(ONE).json()["history"]
        assert [[i["image_key"] for i in v["images"]] for v in history] == [
            [2, 3],
            [2, 3],
            [2, 1],
            [1, 2],
            [],
        ]
        assert photo(fresh, 3, 2) == RED
        assert photo(fresh, 4, 2) == replacement


def test_reading_history_keys_does_not_load_image_bytes(client):
    assert batch(client, RED, BLUE, GOLD).is_success
    assert change(client, ORDER, order=[3, 2, 1]).is_success
    statements = []
    engine = client.app.state.engine

    def record(_conn, _cursor, statement, *_):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        history = client.get(ONE).json()["history"]
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert history[0]["cover"]["image_key"] == 3
    assert all(".data" not in s for s in statements if "cover_assets" in s)


def test_order_review_export_and_historical_publication(client, tmp_path):
    desk.add_account(client)
    xhs.edit(client)
    attached = batch(client, RED, BLUE, GOLD)
    assert attached.status_code == 200, attached.text
    data = attached.json()
    assert data["card"]["revision"] == 3 and data["card"]["image_count"] == 3
    version = data["history"][0]
    assert version["cover"] == version["images"][0]
    assert [i["mime"] for i in version["images"]] == ["image/png", "image/jpeg", "image/webp"]
    assert data["history"][1]["images"] == []
    first = approve(client, [1, 2, 3])
    initial = client.post(xhs.MANUAL, json=xhs.report(client)).json()
    assert initial["records"][0]["image_count"] == 3
    reordered = change(client, ORDER, order=[3, 1, 2]).json()
    assert reordered["card"]["status"] == "draft"
    assert reordered["history"][0]["cover"]["mime"] == "image/webp"
    assert reordered["history"][0]["events"] == []
    assert client.post(xhs.BUNDLE, json=first).status_code == 409
    assert change(client, xhs.BUNDLE).status_code == 403
    assert change(client, EXPORT + "?position=2").status_code == 403
    assert client.post(xhs.MANUAL, json=xhs.report(client)).status_code == 403
    xhs.edit(client, title="换一个标题")
    assert asset_count(client) == 3
    latest = approve(client, [3, 2, 1])
    assert latest["revision"] == 5
    with sample.local(tmp_path) as fresh:
        for position, image in enumerate([GOLD, RED, BLUE], 1):
            assert photo(fresh, 5, position) == image
            response = fresh.post(EXPORT, params={"position": position}, json=latest)
            assert response.content == image
            assert f"-v5-{position:02}." in response.headers["content-disposition"]
        assert fresh.get(ONE + "/versions/5/cover").content == GOLD
        assert fresh.post(EXPORT, json=latest).content == GOLD
        assert photo(fresh, 3, 1) == RED and photo(fresh, 3, 3) == GOLD
        overview = fresh.get(desk.PATH).json()
        assert overview["queue"][0]["image_count"] == 3
        assert overview["records"][0]["revision"] == 3
        assert not overview["records"][0]["current"]
        result = fresh.post(xhs.BUNDLE, json=latest)
        with ZipFile(BytesIO(result.content)) as zipped:
            assert zipped.namelist() == [
                "title.txt",
                "body.txt",
                "01-cover.webp",
                "02.png",
                "03.jpg",
            ]
            assert zipped.read("title.txt").decode() == "换一个标题"
            assert zipped.read("body.txt").decode() == xhs.BODY
            assert [zipped.read(n) for n in zipped.namelist()[2:]] == [GOLD, RED, BLUE]


def test_every_current_position_is_required_for_approval(client):
    assert batch(client, RED, BLUE).is_success
    assert change(client, DECISION, action="submit", checked_images=[1, 2]).status_code == 422
    assert change(client, DECISION, action="submit").is_success
    pending = sample.expected(client)
    for wrong in [None, [], True, [1], [2, 2], [2, "1"], [True, 2], [1, 2, 3], [0, 1], [2, 10]]:
        assert change(client, DECISION, action="approve", checked_images=wrong).status_code == 422
    assert change(client, DECISION, action="approve").status_code == 422
    assert sample.expected(client) == pending
    assert client.get(desk.PATH).json()["queue"] == []
    assert change(client, DECISION, action="return", reason="请修改第 2 张").is_success
    ready = approve(client, [2, 1])
    events = client.get(ONE).json()["history"][0]["events"]
    assert [entry["checked_images"] for entry in events] == [None, None, None, [1, 2]]
    assert client.post(ORDER, json=ready | {"order": [2, 1]}).is_success
    old = pending | {"action": "approve", "checked_images": [1, 2]}
    assert client.post(DECISION, json=old).status_code == 409
    assert change(client, DECISION, action="submit").is_success
    assert change(client, DECISION, action="approve").status_code == 422


def test_batch_is_atomic_and_limited(client, monkeypatch):
    assert batch(client, RED, b"invalid").status_code == 422
    assert batch(client, RED, RED).status_code == 409
    assert batch(client, *[RED] * 10).status_code == 422
    with monkeypatch.context() as mp:
        mp.setattr(covers, "MAX_COVER_BYTES", len(RED))
        assert batch(client, RED, BLUE).status_code == 413
    assert sample.expected(client) == sample.START and asset_count(client) == 0
    assert batch(client, RED).is_success
    assert batch(client, BLUE, RED).status_code == 409
    assert asset_count(client) == 1
    many = [sample.pixels(color=(i, 1, 2)) for i in range(9)]
    assert batch(client, *many).status_code == 409
    assert batch(client, *many[:8]).json()["card"]["image_count"] == 9
    assert batch(client, GOLD).status_code == 409
    assert asset_count(client) == 9
    assert change(client, REMOVE + "?position=1").json()["card"]["image_count"] == 8
    assert photo(client, 4, 1) == many[0]
    assert change(client, REMOVE + "?position=9").status_code == 409
    assert batch(client, GOLD).is_success
    assert photo(client, 5, 9) == GOLD


def test_isolation_and_invalid_positions_and_orders(client):
    assert batch(client, RED, BLUE).is_success
    state = sample.expected(client)
    assert batch(client, GOLD, state=sample.START).status_code == 409
    assert batch(client, GOLD, path=sample.OTHER + "/cover/batch").status_code == 404
    assert change(client, sample.OTHER + "/cover/order", order=[2, 1]).status_code == 404
    assert client.get(sample.OTHER + "/versions/2/cover?position=2").status_code == 404
    for order in [[], [1], [2, 2], [1, 3], [0, 1], [1, 2, 3], [1, "2"], [True, 2]]:
        assert change(client, ORDER, order=order).status_code == 422
    assert change(client, ORDER, order=[1, 2]).status_code == 409
    assert change(client, ORDER, order=[2, 1], asset_id=1).status_code == 422
    assert set_photo(client, GOLD, 4).status_code == 409
    assert set_photo(client, RED, 2).status_code == 409
    assert client.get(ONE + "/versions/2/cover?position=3").status_code == 404
    for value in ["0", "10", "abc", "-1"]:
        assert client.get(ONE + "/versions/2/cover?position=" + value).status_code == 422
        assert change(client, REMOVE + "?position=" + value).status_code == 422
    edit = dict(title="标题", body="正文", channel="X", audience="学生", kind="短帖")
    assert change(client, ONE + "/edit", **edit).status_code == 409
    assert sample.expected(client) == state
    assert change(client, REMOVE + "?position=2").is_success
    assert change(client, ONE + "/edit", **edit).is_success
    assert batch(client, BLUE).status_code == 409
    assert set_photo(client, BLUE, 2).status_code == 409
    assert sample.attach(client, BLUE, sample.expected(client)).is_success


def test_caption_restore_follows_image_after_reordering(client):
    assert sample.attach(client, RED).is_success
    assert set_photo(client, BLUE, 2).is_success
    assert set_photo(client, GOLD, 2).is_success
    assert photo(client, 4, 2) == GOLD
    art = sample.pixels(color="orange")
    layout = json.dumps([lettering.CAPTION])

    def typeset(position, file, source=None):
        files = {"file": ("image.png", file)}
        if source:
            files["source"] = ("original.png", source)
        return client.post(
            TYPESET,
            params={"position": position},
            data=sample.expected(client) | {"layout": layout},
            files=files,
        )

    assert typeset(3, art).status_code == 409
    assert typeset(2, art).is_success
    assert photo(client, 5, 2, True) == GOLD
    assert photo(client, 5, 2) == art
    assert photo(client, 5, 1) == RED
    assert change(client, ORDER, order=[2, 1]).is_success
    assert photo(client, 6, 1, True) == GOLD
    assert change(client, RESTORE + "?position=2").status_code == 409
    assert change(client, RESTORE).is_success
    assert photo(client, 7, 1) == GOLD and photo(client, 7, 2) == RED
    assert typeset(3, art, source=BLUE).is_success
    assert photo(client, 8, 3, True) == BLUE
    assert change(client, RESTORE + "?position=3").is_success
    assert photo(client, 9, 3) == BLUE
    assert photo(client, 8, 3) == art


def test_local_art_provenance_and_stale_retry(client, monkeypatch, tmp_path):
    local = sample.pixels(size=engine.SIZES["square"])
    monkeypatch.setattr(engine, "generate", lambda *_: local)
    assert client.post(ONE + "/cover/generate", json=sample.DRAW).content == local
    data = batch(client, RED, local).json()
    assert [x["origin"] for x in data["history"][0]["images"]] == ["upload", "local"]
    state = sample.expected(client)
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, ORDER, json=state | {"order": [2, 1]})
        second = pool.submit(batch, peer, GOLD, state=state)
        assert sorted([first.result().status_code, second.result().status_code]) == [200, 409]
    assert sample.expected(client)["revision"] == 3


def test_migrate_legacy_approval_and_protect_history(client):
    xhs.edit(client)
    assert sample.attach(client, RED, sample.expected(client)).is_success
    approved = sample.approve(client)
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend/migrations").replace("%", "%%"))
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0008_xhs_assistant")
        command.upgrade(config, "head")
    assert client.post(EXPORT, json=approved).content == RED
    with ZipFile(BytesIO(client.post(xhs.BUNDLE, json=approved).content)) as zipped:
        assert zipped.namelist() == ["title.txt", "body.txt", "cover.png"]
    assert batch(client, BLUE).is_success
    assert change(client, REMOVE).is_success
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="历史版本"):
            command.downgrade(config, "0008_xhs_assistant")
    assert photo(client, 4, 2) == BLUE
