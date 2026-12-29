"""Local preview and approval. The test suite never starts the GPU or reads real files."""

import subprocess
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.art import engine
from app.config import Settings
from app.main import create_app
from app.review import covers

BASE = "/api/products/1"
ONE = BASE + "/review/1"
OTHER = "/api/products/2/review/1"
START = {"revision": 1, "event_id": 0}
DRAW = START | {"prompt": "插画，桌上的一本笔记", "shape": "square"}
CHOICE = {
    "topic": "离线笔记",
    "channel": "小红书",
    "kind": "短帖",
    "audience": "学生",
    "document_id": 3,
    "number": 2,
    "blocks": [3],
}


def pixels(fmt="PNG", color="green", size=(12, 8)):
    data = BytesIO()
    Image.new("RGB", size, color).save(data, format=fmt)
    return data.getvalue()


def local(path):
    return TestClient(
        create_app(Settings(path, local_art=True)),
        base_url="http://127.0.0.1:8000",
        headers={"X-MarketFlow": "1"},
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "installed", lambda: True)
    monkeypatch.setattr(engine, "_run", lambda *a, **kw: pytest.fail("Unexpected engine call"))
    with local(tmp_path) as client:
        assert client.post(BASE + "/drafts/template", json=CHOICE).status_code == 201
        yield client


def expected(client):
    card = client.get(ONE).json()["card"]
    return {"revision": card["revision"], "event_id": card["event_id"]}


def attach(client, content, state=START, path=ONE):
    return client.post(
        path + "/cover",
        data=state,
        files={"file": ("private-filename.png", content, "image/png")},
    )


def approve(client):
    for action in ("submit", "approve"):
        response = client.post(ONE + "/decision", json=expected(client) | {"action": action})
        assert response.status_code == 200
    return expected(client)


@pytest.mark.parametrize("fmt,ext", [("PNG", "png"), ("WEBP", "webp"), ("JPEG", "jpg")])
def test_cover_format_approval_and_persistence(client, tmp_path, fmt, ext):
    data = pixels(fmt)
    res = attach(client, data)
    assert res.status_code == 200
    assert "private-filename" not in res.text
    manuscript = res.json()
    assert manuscript["card"]["has_cover"]
    assert manuscript["history"][0]["cover"] == {
        "image_key": 1,
        "mime": f"image/{fmt.lower()}",
        "size": len(data),
        "width": 12,
        "height": 8,
        "origin": "upload",
        "layout": None,
    }
    assert manuscript["history"][1]["cover"] is None
    assert client.get(ONE + "/versions/1/cover").status_code == 404
    assert client.post(ONE + "/cover/export", json=expected(client)).status_code == 403
    assert attach(client, data, expected(client)).status_code == 409
    approved = approve(client)
    with local(tmp_path) as fresh:
        preview = fresh.get(ONE + "/versions/2/cover")
        assert preview.content == data
        assert preview.headers["cache-control"] == "no-store"
        assert preview.headers["cross-origin-resource-policy"] == "same-origin"
        output = fresh.post(ONE + "/cover/export", json=approved)
        assert output.content == data
        assert f"marketflow-1-v2.{ext}" in output.headers["content-disposition"]
        assert output.headers["content-type"] == f"image/{fmt.lower()}"


def test_add_replace_remove_is_independent_and_reopens_review(client):
    before = approve(client)
    assert client.post(ONE + "/cover/export", json=before).status_code == 404
    green = pixels()
    added = attach(client, green, before).json()
    assert added["card"]["revision"] == 2
    assert added["card"]["status"] == "draft"
    assert client.post(ONE + "/export", json=before).status_code == 409

    second = approve(client)
    blue = pixels(color="blue")
    assert attach(client, blue, before).status_code == 409
    replaced = attach(client, blue, second).json()
    assert replaced["card"]["status"] == "draft"
    assert client.post(ONE + "/cover/export", json=second).status_code == 409
    assert client.get(ONE + "/versions/2/cover").content == green
    fields = dict(title="新标题", body="修订", channel="X", audience="读者", kind="短帖")
    edited = client.post(ONE + "/edit", json=expected(client) | fields).json()
    assert edited["card"]["revision"] == 4
    assert client.get(ONE + "/versions/4/cover").content == blue
    current = approve(client)
    assert client.post(ONE + "/cover/remove", json=second).status_code == 409
    result = client.post(ONE + "/cover/remove", json=current).json()
    assert result["card"]["status"] == "draft"
    assert not result["card"]["has_cover"]
    assert result["history"][1]["cover"]
    assert client.get(ONE + "/versions/4/cover").content == blue
    assert client.get(ONE + "/versions/5/cover").status_code == 404
    assert client.post(ONE + "/cover/remove", json=expected(client)).status_code == 409


def test_image_validation_and_isolation(client, monkeypatch):
    for bad in (b"", b"<svg/>", b"GIF89a", pixels()[:35]):
        assert attach(client, bad).status_code == 422
    animation = BytesIO()
    Image.new("RGB", (10, 10), "red").save(
        animation, "PNG", save_all=True, append_images=[Image.new("RGB", (10, 10), "green")]
    )
    assert attach(client, animation.getvalue()).status_code == 422
    monkeypatch.setattr(covers, "MAX_COVER_BYTES", 500)
    monkeypatch.setattr(covers, "MAX_PIXELS", 100)
    assert attach(client, b"0" * 501).status_code == 413
    assert attach(client, pixels(size=(11, 10))).status_code == 413
    assert attach(client, pixels(), {"revision": "bad", "event_id": 0}).status_code == 422
    assert expected(client) == START
    assert attach(client, pixels(), path=OTHER).status_code == 404
    assert attach(client, pixels()).status_code == 200
    assert client.get(OTHER + "/versions/2/cover").status_code == 404
    assert client.get(OTHER + "/cover/status").status_code == 404
    assert client.post(OTHER + "/cover/generate", json=DRAW).status_code == 404
    assert client.post(OTHER + "/cover/remove", json=expected(client)).status_code == 404
    assert client.post(OTHER + "/cover/export", json=approve(client)).status_code == 404


def test_preview_never_applies_or_debits_and_stale_preview_is_rejected(client, monkeypatch):
    image = pixels(size=engine.SIZES["square"])
    calls = []

    def fake(prompt, shape):
        calls.append((prompt, shape))
        return image

    monkeypatch.setattr(engine, "generate", fake)
    assert client.get(ONE + "/cover/status").json() == {"enabled": True, "installed": True}
    budget = client.get(BASE + "/drafts").json()["budget"]
    for bad in ({"prompt": " "}, {"shape": "other"}, {"path": "extra"}, {"prompt": "a" * 601}):
        assert client.post(ONE + "/cover/generate", json=DRAW | bad).status_code == 422
    generated = client.post(ONE + "/cover/generate", json=DRAW)
    assert generated.content == image
    assert expected(client) == START
    added = attach(client, generated.content).json()
    assert added["history"][0]["cover"]["origin"] == "local"
    assert added["card"]["status"] == "draft"
    assert client.post(ONE + "/cover/generate", json=DRAW).status_code == 409
    assert attach(client, image).status_code == 409
    assert calls == [(DRAW["prompt"], "square")]
    assert client.get(BASE + "/drafts").json()["budget"] == budget


def test_preview_disabled_and_failed(client, monkeypatch):
    state = client.app.state
    state.settings = replace(state.settings, local_art=False)
    path = ONE + "/cover/generate"
    assert client.get(ONE + "/cover/status").json() == {"enabled": False, "installed": False}
    assert client.post(path, json=DRAW).status_code == 403
    state.settings = replace(state.settings, local_art=True)
    monkeypatch.setattr(engine, "installed", lambda: False)
    assert client.post(path, json=DRAW).status_code == 503
    monkeypatch.setattr(engine, "generate", lambda *args: pixels())
    assert client.post(path, json=DRAW).status_code == 502
    assert expected(client) == START


def test_local_engine_isolated_and_timeout(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "ART", tmp_path)
    monkeypatch.setattr(engine, "installed", lambda: True)
    monkeypatch.setattr(engine, "_verify_installation", lambda: None)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-secret")
    prompt = "插画 --output example"
    commands = []

    def simulate(command, **kwargs):
        commands.append(command)
        assert not kwargs.get("shell")
        assert "DEEPSEEK_API_KEY" not in kwargs["env"]
        assert all(prompt not in value for value in command)
        folder = Path(kwargs["cwd"])
        if "--list-devices" in command:
            return subprocess.CompletedProcess(command, 0, b"Vulkan0\tIntel\nVulkan1\tNVIDIA GPU\n")
        assert "vulkan1" in command
        assert (folder / "prompt.txt").read_text(encoding="utf-8") == prompt
        with pytest.raises(HTTPException) as locked:
            engine.generate("another", "square")
        assert locked.value.status_code == 409
        raise subprocess.TimeoutExpired(command, 300)

    monkeypatch.setattr(subprocess, "run", simulate)
    with pytest.raises(HTTPException) as err:
        engine.generate(prompt, "wide")
    assert err.value.status_code == 504
    assert not engine._slot.locked()
    assert len(commands) == 2 and not list(tmp_path.iterdir())
