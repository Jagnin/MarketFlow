"""Verified layout metadata and original reuse with synthetic images in temporary databases."""

from copy import deepcopy

import test_covers as sample
import test_gallery as gallery
import test_lettering as lettering
from test_series import adopt
from test_series import client as client

from app.art import engine

PLAN = sample.ONE + "/plan"
BRAND = {"name": "松页笔记", "font": "serif", "palette": "pine"}
POINTS = ["概念", "例子", "问题"]
PAGES = [
    {"heading": text, "caption": "课堂记录", "prompt": "窗边的书桌"}
    for text in ("笔记", "课前", "课上", "课后")
]
PAGES[1]["variant"] = "auto"
PAGES[2]["points"] = POINTS
SOURCES = [sample.pixels(color=(i, 1, 2)) for i in range(4)]
FILES = [sample.pixels(color=(i, 2, 3)) for i in range(4)]


def layout(index, variant, total=4):
    heading = lettering.CAPTION | {"text": PAGES[index]["heading"]}
    caption = lettering.CAPTION | {"text": PAGES[index]["caption"], "y": 78, "height": 22}
    if variant != "classic":
        heading["design"] = {
            "brand": BRAND,
            "index": index,
            "total": total,
            "variant": variant,
            "points": POINTS if variant == "knowledge" else [],
        }
    return [heading, caption]


LAYOUTS = [
    layout(i, variant) for i, variant in enumerate(["cover", "step", "knowledge", "summary"])
]


def save(client, pages=PAGES, version=0, brand=BRAND):
    plan = {
        "style": "校园纸雕",
        "shape": "square",
        "version": version,
        "pages": pages,
        "brand": brand,
    }
    result = client.post(PLAN + "/save", json=sample.expected(client) | plan)
    assert result.is_success, result.text


def group(client, layouts=LAYOUTS, **options):
    return adopt(client, layouts=layouts, files=FILES, sources=SOURCES, **options)


def test_snapshot_survives_reordering_and_can_be_corrected_or_removed(client):
    save(client)
    result = group(client, plan_version=1)
    assert result.status_code == 200, result.text
    latest = result.json()["history"][0]
    assert [image["layout"] for image in latest["images"]] == LAYOUTS
    assert client.get(PLAN).json()["plan"]["brand"] == BRAND
    assert gallery.change(client, gallery.ORDER, order=[3, 2, 1, 4]).is_success
    approved = gallery.approve(client, [1, 2, 3, 4])

    correct = deepcopy(LAYOUTS[2])
    correct[0]["text"] = "听讲时"
    correct[1]["text"] = "先把问题记下来"
    assert lettering.apply(client, layout=correct, source=SOURCES[2]).status_code == 409
    for patch in ({"index": 0}, {"points": ["甲", "乙"]}, {"brand": BRAND | {"name": "其他"}}):
        edited = deepcopy(correct)
        edited[0]["design"].update(patch)
        assert lettering.apply(client, layout=edited).status_code == 409
    assert sample.expected(client) == approved
    edited = lettering.apply(client, layout=correct).json()
    assert edited["card"]["status"] == "draft"
    assert edited["history"][0]["cover"]["layout"] == correct
    assert edited["history"][1]["cover"]["layout"] == LAYOUTS[2]
    assert edited["history"][2] == latest
    assert gallery.photo(client, 4, 1, True) == SOURCES[2]
    classic = lettering.apply(client, file=sample.pixels(color="orange")).json()
    assert classic["history"][0]["cover"]["layout"] == [lettering.CAPTION]
    assert classic["history"][1]["cover"]["layout"] == correct
    assert gallery.photo(client, 5, 1, True) == SOURCES[2]


def test_brand_mismatch_rolls_back_all_images_and_plan_copy(client):
    save(client)
    assert group(client).status_code == 409
    for patch in (
        {"index": 1},
        {"total": 5},
        {"points": POINTS[::-1]},
        {"variant": "step", "points": []},
        {"brand": BRAND | {"font": "sans"}},
        {"brand": BRAND | {"palette": "ocean"}},
        {"brand": BRAND | {"name": ""}},
    ):
        layouts = deepcopy(LAYOUTS)
        layouts[2][0]["design"].update(patch)
        assert group(client, layouts, plan_version=1).status_code == 409
    missing = deepcopy(LAYOUTS)
    del missing[2][0]["design"]
    assert group(client, missing, plan_version=1).status_code == 409
    assert gallery.asset_count(client) == 0
    assert sample.expected(client) == sample.START
    assert group(client, plan_version=1).is_success


def test_reject_invalid_design_shape_and_placement(client):
    save(client)
    for patch in (
        {"index": True},
        {"index": 4},
        {"total": 10},
        {"variant": "auto"},
        {"points": ["孤立"]},
        {"points": ["标题", "字" * 11]},
        {"points": ["标题", "换\n行"]},
        {"variant": "summary"},
        {"brand": BRAND | {"font": "html"}},
        {"payload": "test"},
    ):
        layouts = deepcopy(LAYOUTS)
        layouts[2][0]["design"].update(patch)
        assert group(client, layouts, plan_version=1).status_code == 422
    misplaced = deepcopy(LAYOUTS)
    misplaced[1][1]["design"] = misplaced[1][0].pop("design")
    assert group(client, misplaced, plan_version=1).status_code == 422
    for i, limit in enumerate([24, 40]):
        long = deepcopy(LAYOUTS)
        long[1][i]["text"] = "字" * (limit + 1)
        assert group(client, long, plan_version=1).status_code == 422
    assert gallery.asset_count(client) == 0


def test_manual_layout_overrides_and_unused_points(client):
    variants = ["summary", "classic", "step", "knowledge"]
    pages = [
        page | {"variant": choice, "points": POINTS}
        for page, choice in zip(PAGES, variants, strict=True)
    ]
    save(client, pages)
    layouts = [layout(i, variant) for i, variant in enumerate(variants)]
    result = group(client, layouts, plan_version=1)
    assert result.is_success, result.text
    images = result.json()["history"][0]["images"]
    assert [image["layout"] for image in images] == layouts
    assert client.get(PLAN).json()["plan"]["pages"] == pages


def test_reuse_same_original_before_and_after_typesetting_and_restart(
    client, monkeypatch, tmp_path
):
    size = engine.SIZES["square"]
    source = sample.pixels(size=size)
    monkeypatch.setattr(engine, "generate", lambda *_: source)
    assert client.post(sample.ONE + "/cover/generate", json=sample.DRAW).content == source
    assert sample.attach(client, source).is_success
    save(client, PAGES[:1])
    approved = sample.approve(client)
    with sample.local(tmp_path) as peer:
        for n, color in enumerate(["purple", "gold"], start=3):
            output = sample.pixels(size=size, color=color)
            result = adopt(
                peer,
                replace="true",
                plan_version=1,
                sources=[source],
                files=[output],
                layouts=[layout(0, "cover", total=1)],
            )
            assert result.is_success, result.text
            data = result.json()
            assert data["card"]["status"] == "draft"
            assert data["history"][0]["cover"]["origin"] == "local"
            assert gallery.photo(peer, n, 1, True) == source
            assert gallery.asset_count(peer) == n - 1
        assert peer.post(gallery.EXPORT, json=approved).status_code == 409
        assert gallery.change(peer, gallery.RESTORE).is_success
        assert gallery.photo(peer, 5, 1) == source
        assert gallery.asset_count(peer) == 3


def test_color_or_position_change_cannot_borrow_local_provenance(client, monkeypatch):
    size = engine.SIZES["square"]
    local = sample.pixels(size=size)
    second = sample.pixels(size=size, color="cyan")
    monkeypatch.setattr(engine, "generate", lambda *_: local)
    assert client.post(sample.ONE + "/cover/generate", json=sample.DRAW).content == local
    assert gallery.batch(client, local, second).is_success
    save(client, PAGES[:2])
    changed = adopt(
        client,
        replace="true",
        plan_version=1,
        sources=[sample.pixels(size=size, color="maroon"), local],
        files=[sample.pixels(size=size, color=color) for color in ("blue", "gold")],
        layouts=[layout(0, "cover", 2), layout(1, "summary", 2)],
    )
    assert changed.is_success, changed.text
    history = changed.json()["history"]
    assert [img["origin"] for img in history[1]["images"]] == ["local", "upload"]
    assert [img["origin"] for img in history[0]["images"]] == ["upload", "upload"]
    assert gallery.asset_count(client) == 6
