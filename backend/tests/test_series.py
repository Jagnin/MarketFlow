"""Adopt synthetic pages in temporary workspaces without model or network calls."""

import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
import test_covers as sample
import test_gallery as gallery
from fastapi import HTTPException
from PIL import Image
from test_lettering import CAPTION

from app.art import engine
from app.review import covers, service

SOURCES = [gallery.BLUE, gallery.GOLD]
FILES = [gallery.RED, sample.pixels(color="purple")]
LAYOUTS = [
    [CAPTION | {"text": title}, CAPTION | {"text": "校园笔记", "y": 70, "theme": "pine"}]
    for title in ("封面", "离线阅读")
]


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as c:
        assert c.post(sample.BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        yield c


def adopt(
    client, *, sources=SOURCES, files=FILES, layouts=LAYOUTS, path=sample.ONE, state=None, **extra
):
    uploads = [("sources", ("private.jpg", data)) for data in sources]
    uploads += [("files", ("rendered.png", data)) for data in files]
    data = {"replace": "false", "layouts": json.dumps(layouts)}
    data.update(state or sample.expected(client))
    return client.post(path + "/cover/series", data=data | extra, files=uploads)


def test_confirm_whole_replacement_preserve_previous_approval_and_restore(client, tmp_path):
    assert adopt(client, replace="true").status_code == 409
    assert gallery.batch(client, gallery.RED, gallery.BLUE, gallery.GOLD).is_success
    approved = gallery.approve(client, [1, 2, 3])
    previous = client.get(sample.ONE).json()["history"]
    assert adopt(client).status_code == 409
    assert gallery.asset_count(client) == 3
    result = adopt(client, replace="true")
    assert result.status_code == 200, result.text
    assert "private.jpg" not in result.text and "source_id" not in result.text
    current = result.json()
    card = current["card"]
    assert (card["revision"], card["status"], card["event_id"], card["image_count"]) == (
        3,
        "draft",
        0,
        2,
    )
    assert current["history"][1:] == previous
    latest = current["history"][0]
    assert not latest["events"] and latest["cover"] == latest["images"][0]
    assert [image["layout"] for image in latest["images"]] == LAYOUTS
    for key in ("title", "body", "audience", "source", "number", "excerpts"):
        assert latest[key] == previous[0][key]
    assert client.post(gallery.EXPORT, json=approved).status_code == 409
    assert gallery.change(client, gallery.EXPORT).status_code == 403
    assert adopt(client, replace="true").status_code == 409
    assert gallery.asset_count(client) == 7

    with sample.local(tmp_path) as peer:
        assert gallery.photo(peer, 2, 3) == gallery.GOLD
        for index, output in enumerate(FILES, 1):
            assert gallery.photo(peer, 3, index) == output
            assert gallery.photo(peer, 3, index, True) == SOURCES[index - 1]
        state = gallery.approve(peer, [1, 2])
        assert peer.post(gallery.EXPORT + "?position=2", json=state).content == FILES[1]
        restored = gallery.change(peer, gallery.RESTORE + "?position=2").json()
        assert restored["card"]["status"] == "draft"
        assert restored["history"][0]["images"][1]["layout"] is None
        assert gallery.photo(peer, 4, 1) == FILES[0]
        assert gallery.photo(peer, 4, 2) == SOURCES[1]
        assert gallery.photo(peer, 3, 2) == FILES[1]


def test_provenance_is_scoped_to_the_source_and_revision(client, monkeypatch):
    size = engine.SIZES["square"]
    source = sample.pixels(size=size)
    output = sample.pixels(color="navy", size=size)
    monkeypatch.setattr(engine, "generate", lambda *_: source)
    assert client.post(sample.ONE + "/cover/generate", json=sample.DRAW).content == source
    response = adopt(client, sources=[source, SOURCES[1]], files=[output, FILES[1]])
    assert response.status_code == 200, response.text
    images = response.json()["history"][0]["images"]
    assert [image["origin"] for image in images] == ["local", "upload"]
    assert gallery.photo(client, 2, 1, True) == source
    single = adopt(client, replace="true", sources=[source], files=[output], layouts=LAYOUTS[:1])
    assert single.json()["history"][0]["cover"]["origin"] == "upload"
    assert client.get(sample.OTHER + "/versions/2/cover?original=true").status_code == 404


def test_plan_and_images_are_adopted_together_only_if_version_and_text_match(client):
    path = sample.ONE + "/plan"
    assert adopt(client, plan_version=1).status_code == 409
    pages = [
        {"heading": heading["text"], "caption": caption["text"], "prompt": "书桌上的笔记本"}
        for heading, caption in LAYOUTS
    ]
    first = {"style": "水墨", "shape": "wide", "pages": pages, "version": 0}
    assert client.post(path + "/save", json=sample.START | first).is_success
    second = first | {"style": "简洁插画", "version": 1}
    assert client.post(path + "/save", json=sample.START | second).is_success
    assert adopt(client, plan_version=1).status_code == 409
    assert adopt(client, plan_version=2, layouts=LAYOUTS[::-1]).status_code == 409
    changed = [LAYOUTS[0], [LAYOUTS[1][0], LAYOUTS[1][1] | {"text": "更换副标题"}]]
    assert adopt(client, plan_version=2, layouts=changed).status_code == 409
    single = adopt(
        client, plan_version=2, sources=SOURCES[:1], files=FILES[:1], layouts=LAYOUTS[:1]
    )
    assert single.status_code == 409
    assert gallery.asset_count(client) == 0
    assert sample.expected(client) == sample.START
    assert client.get(path).json()["plan"] == second | {"version": 2}

    result = adopt(client, plan_version=2)
    assert result.status_code == 200, result.text
    assert result.json()["card"]["revision"] == 2
    assert client.get(path).json()["plan"] == second
    assert gallery.asset_count(client) == 4


def test_reject_wrong_target_and_stale_decision_or_version(client):
    assert adopt(client, path=sample.OTHER).status_code == 404
    assert gallery.change(client, gallery.DECISION, action="submit").is_success
    assert adopt(client, state=sample.START).status_code == 409
    pending = sample.expected(client)
    edit = dict(title="标题", body="正文", channel="X", audience="学生", kind="短帖")
    assert gallery.change(client, sample.ONE + "/edit", **edit).is_success
    assert adopt(client, state=pending).status_code == 409
    assert (
        adopt(client, files=FILES[:1], sources=SOURCES[:1], layouts=LAYOUTS[:1]).status_code == 409
    )
    assert gallery.asset_count(client) == 0


def test_invalid_uploads_are_atomic(client, monkeypatch):
    for params in (
        {"sources": []},
        {"sources": SOURCES[:1]},
        {"files": FILES[:1]},
        {"layouts": LAYOUTS[:1]},
        {"layouts": [LAYOUTS[0], [CAPTION]]},
        {"layouts": [LAYOUTS[0], [CAPTION, CAPTION]]},
        {"layouts": [LAYOUTS[0], [CAPTION | {"theme": "bad"}, LAYOUTS[1][1]]]},
        {"sources": [SOURCES[0], b"bad"]},
        {"files": [FILES[0], b"bad"]},
        {"files": [FILES[0], sample.pixels("JPEG")]},
        {"files": [FILES[0], sample.pixels(size=(13, 8))]},
        {"replace": []},
        {"replace": "yes"},
        {"replace": "0"},
        {"replace": ["false", "true"]},
        {"plan_version": "0"},
        {"plan_version": ""},
        {"plan_version": ["1", "2"]},
        {"asset_id": 42},
        {"source_id": 42},
        {"origin": "local"},
        {"state": sample.START | {"layouts": "invalid"}},
        {"files": FILES * 5, "sources": SOURCES * 5, "layouts": LAYOUTS * 5},
    ):
        assert adopt(client, **params).status_code == 422, params.keys()
    assert adopt(client, files=FILES[:1] * 2).status_code == 409
    assert adopt(client, sources=SOURCES[:1] * 2).status_code == 409
    assert adopt(client, sources=FILES).status_code == 409
    monkeypatch.setattr(covers, "MAX_COVER_BYTES", 1024)
    assert adopt(client, files=[FILES[0], b"B" * 1025]).status_code == 413
    assert adopt(client, sources=[SOURCES[0], b"B" * 1025]).status_code == 413
    assert gallery.asset_count(client) == 0
    assert sample.expected(client) == sample.START


def test_nine_pairs_over_default_multipart_cap(client):
    def uncompressed(color):
        buffer = BytesIO()
        Image.new("RGB", (512, 512), color).save(buffer, format="PNG", compress_level=0)
        return buffer.getvalue()

    sources = [uncompressed((i, 1, 2)) for i in range(9)]
    files = [uncompressed((i, 3, 4)) for i in range(9)]
    result = adopt(client, sources=sources, files=files, layouts=[LAYOUTS[0]] * 9)
    assert result.status_code == 200, result.text
    assert result.json()["card"]["image_count"] == 9
    assert gallery.photo(client, 2, 9) == files[-1]
    assert gallery.asset_count(client) == 18


def test_failure_after_revision_flush_leaves_no_orphans(client, monkeypatch):
    append = service.append_revision

    def fail(*args, **kwargs):
        append(*args, **kwargs)
        raise HTTPException(409, "模拟写入失败")

    monkeypatch.setattr(service, "append_revision", fail)
    assert adopt(client).json()["detail"] == "模拟写入失败"
    assert gallery.asset_count(client) == 0
    assert sample.expected(client) == sample.START


def test_concurrent_adoption_creates_only_one_revision(client, tmp_path):
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(adopt, c, state=sample.START) for c in (client, peer)]
        assert sorted(call.result().status_code for call in calls) == [200, 409]
    assert gallery.asset_count(client) == 4
    assert sample.expected(client) == {"revision": 2, "event_id": 0}
