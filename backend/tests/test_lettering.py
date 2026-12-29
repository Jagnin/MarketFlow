"""Exercise reversible local caption edits with synthetic image fixtures."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest
import test_covers as sample
from PIL import Image

from app.art import engine, ocr

ONE = sample.ONE
CAPTION = dict(text="校园里的离线笔记", x=0, y=0, width=100, height=25, theme="paper")


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as client:
        assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        yield client


def apply(client, *, source=None, file=None, state=None, layout=None, path=ONE):
    files = {"file": ("cover.png", file or sample.pixels(color="blue"))}
    if source is not None:
        files["source"] = ("original", source)
    return client.post(
        path + "/cover/typeset",
        data=(state or sample.expected(client))
        | {"layout": json.dumps(layout if layout is not None else [CAPTION])},
        files=files,
    )


def test_edit_review_reedit_restore(client, monkeypatch):
    size = engine.SIZES["square"]
    base = sample.pixels(size=size)
    monkeypatch.setattr(engine, "generate", lambda *args: base)
    assert client.post(ONE + "/cover/generate", json=sample.DRAW).content == base
    first = sample.pixels(size=size, color="navy")
    result = apply(client, source=base, file=first)
    assert result.status_code == 200
    asset = result.json()["history"][0]["cover"]
    assert asset["origin"] == "local" and asset["layout"] == [CAPTION]
    assert client.get(ONE + "/versions/2/cover?original=true").content == base
    assert client.get(sample.OTHER + "/versions/2/cover?original=true").status_code == 404
    assert client.post(ONE + "/cover/export", json=sample.expected(client)).status_code == 403
    approved = sample.approve(client)
    assert client.post(ONE + "/cover/export", json=approved).content == first

    second = sample.pixels(size=size, color="yellow")
    layout = [CAPTION | {"text": "新标题"}, CAPTION | {"text": "第二处", "y": 60}]
    assert apply(client, file=first).status_code == 409
    assert apply(client, file=second, state=sample.START).status_code == 409
    result = apply(client, file=second, layout=layout).json()
    assert result["card"]["status"] == "draft"
    assert result["history"][0]["cover"]["layout"] == layout
    assert result["history"][0]["cover"]["origin"] == "local"
    assert result["history"][1]["cover"]["layout"] == [CAPTION]
    assert client.get(ONE + "/versions/3/cover?original=true").content == base
    assert client.get(ONE + "/versions/2/cover").content == first
    assert client.post(ONE + "/cover/export", json=approved).status_code == 409

    approved = sample.approve(client)
    assert client.post(sample.OTHER + "/cover/restore", json=approved).status_code == 404
    restored = client.post(ONE + "/cover/restore", json=approved).json()
    assert restored["card"]["status"] == "draft"
    assert restored["history"][0]["cover"]["layout"] is None
    assert client.get(ONE + "/versions/4/cover").content == base
    assert client.get(ONE + "/versions/3/cover").content == second
    assert client.post(ONE + "/cover/restore", json=sample.expected(client)).status_code == 409


def test_reject_invalid_layout_or_files(client):
    invalid = [
        [],
        [CAPTION] * 4,
        [CAPTION, CAPTION | {"y": 24}],
        *[
            [CAPTION | patch]
            for patch in [
                {"theme": "other"},
                {"text": " "},
                {"text": "字" * 61},
                {"text": "换\n行"},
                {"x": 2},
                {"y": 90},
                {"height": 51},
                {"height": -1},
                {"width": 8},
                {"source_id": 1},
                {"x": True},
            ]
        ],
    ]
    for layout in invalid:
        assert apply(client, layout=layout).status_code == 422
    assert apply(client).status_code == 409
    assert apply(client, source=b"not a file").status_code == 422
    assert apply(client, source=sample.pixels(size=(10, 12))).status_code == 422
    assert apply(client, source=sample.pixels(), file=sample.pixels("JPEG")).status_code == 422
    assert (
        apply(client, source=sample.pixels(), path=sample.OTHER, state=sample.START).status_code
        == 404
    )
    assert sample.expected(client) == sample.START


def test_original_upload_orientation_and_reuse(client):
    stream = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (8, 12), "green").save(stream, format="JPEG", exif=exif)
    raw = stream.getvalue()
    assert sample.attach(client, raw).status_code == 200
    result = apply(client)
    assert result.status_code == 200
    assert result.json()["history"][0]["cover"]["origin"] == "upload"
    assert client.get(ONE + "/versions/3/cover?original=true").content == raw


def test_scan_read_only_and_never_uses_recognized_text(client, monkeypatch):
    found = ocr.Scan(available=True, regions=[ocr.Region(text="疑似错字", top=8, bottom=21)])
    monkeypatch.setattr(ocr, "recognize", lambda data: found)
    files = {"file": ("original", sample.pixels())}
    assert client.post(ONE + "/cover/scan", files=files).json() == found.model_dump()
    assert client.post(sample.OTHER + "/cover/scan", files=files).status_code == 404
    assert client.post(ONE + "/cover/scan", files={"file": ("bad", b"bad")}).status_code == 422
    assert sample.expected(client) == sample.START
    assert "疑似错字" not in apply(client, source=sample.pixels()).text


def test_recognition_hints_and_offline_fallback(monkeypatch):
    word = SimpleNamespace(bounding_rect=SimpleNamespace(y=8.8, height=11.5))
    line = SimpleNamespace(text="识 别", words=[word])
    regions = []
    ocr.collect([line, line], 100, regions)
    assert regions == [ocr.Region(text="识别", top=8, bottom=21)]

    async def unavailable(data):
        raise OSError("No language pack")

    monkeypatch.setattr(ocr, "_recognize", unavailable)
    assert ocr.recognize(b"raw") == ocr.Scan(available=False, regions=[])
