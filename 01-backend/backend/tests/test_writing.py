"""Exercise the real adapter against a local transport. No network or credentials."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.config import Settings
from app.main import create_app
from app.writing import confirmations, service

KEY = "local-test-placeholder"
ROOT = "/api/products/1"
DRAFTS = ROOT + "/drafts"
OTHER = "/api/products/2/drafts"
CHOICE = {
    "topic": "断网时怎么写笔记？",
    "audience": "学生",
    "channel": "小红书",
    "kind": "短帖",
    "document_id": 3,
    "number": 1,
    "blocks": [3],
}


def workspace(settings):
    return TestClient(
        create_app(settings),
        base_url="http://127.0.0.1:8000",
        headers={"X-MarketFlow": "1"},
    )


def success():
    return {
        "choices": [
            {
                "message": {"content": "示例正文", "reasoning_content": "private reasoning"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 170, "completion_tokens": 50},
    }


@pytest.fixture(autouse=True)
def upstream(monkeypatch):
    calls = []
    options = {"calls": calls, "result": success(), "status": 200}

    def respond(request):
        calls.append(request)
        if "handler" in options:
            return options["handler"](request)
        return httpx.Response(options["status"], json=options["result"])

    original = httpx.Client

    def client(**kwargs):
        assert kwargs["follow_redirects"] is False
        assert kwargs["trust_env"] is False
        return original(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    return options


@pytest.fixture
def live(tmp_path):
    with workspace(Settings(tmp_path, deepseek_key=KEY)) as client:
        yield client


def preview(client):
    response = client.post(DRAFTS + "/preview", json=CHOICE)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, p, path=DRAFTS, **extra):
    return client.post(
        path + "/confirm", json={"ticket": p["ticket"], "confirm_charge": True, **extra}
    )


def test_private_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for k in ("MARKETFLOW_GENERATOR", "DEEPSEEK_API_KEY", "MARKETFLOW_DAILY_BUDGET"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text("DEEPSEEK_API_KEY=" + KEY)
    assert not Settings.load().deepseek_key
    monkeypatch.setenv("MARKETFLOW_GENERATOR", "deepseek")
    monkeypatch.setenv("MARKETFLOW_DAILY_BUDGET", "0.05")
    active = Settings.load()
    assert active.deepseek_key == KEY and KEY not in repr(active)
    assert active.daily_budget == 50000
    for invalid in ["1.234", "-1", "NaN", "free"]:
        monkeypatch.setenv("MARKETFLOW_DAILY_BUDGET", invalid)
        with pytest.raises(ValueError):
            Settings.load()


def test_config_refresh_and_changed_key(tmp_path, monkeypatch, upstream):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for k in list(config.os.environ):
        if k.startswith("MARKETFLOW_") or k == "DEEPSEEK_API_KEY":
            monkeypatch.delenv(k)
    env = tmp_path / ".env"
    # Use the production config loader with an isolated, fictional environment.
    with workspace(None) as c:
        assert not c.get(DRAFTS).json()["enabled"]
        env.write_text(
            "MARKETFLOW_GENERATOR=deepseek\nDEEPSEEK_API_KEY=" + KEY, encoding="utf-8-sig"
        )
        assert c.get(DRAFTS).json()["enabled"]
        p = preview(c)
        env.write_text("MARKETFLOW_GENERATOR=deepseek\nDEEPSEEK_API_KEY=changed")
        assert confirm(c, p).status_code == 409
        p = preview(c)
        env.write_text("MARKETFLOW_GENERATOR=mock")
        assert confirm(c, p).status_code == 403
        env.write_text("MARKETFLOW_DAILY_BUDGET=invalid")
        assert c.get(DRAFTS).status_code == 503
        assert not upstream["calls"]


def test_large_inputs_blocked_and_inert(live, upstream):
    article = "# Test\n\n" + "记" * 4001 + "\n\n![remote](https://example.invalid/img)"
    result = live.post(ROOT + "/documents", files={"file": ("size.md", article.encode())})
    selection = dict(CHOICE, document_id=result.json()["document_id"], blocks=[1])
    assert live.post(DRAFTS + "/preview", json=selection).status_code == 422
    selection["blocks"] = [2]
    p = live.post(DRAFTS + "/preview", json=selection).json()
    assert "example.invalid" in p["messages"][1]["content"]
    assert not upstream["calls"]


def test_offline_workflow_and_immutable_evidence(tmp_path, upstream):
    with workspace(Settings(tmp_path)) as c:
        assert not c.get(DRAFTS).json()["enabled"]
        assert c.post(DRAFTS + "/check-key", json={}).status_code == 403
        assert c.post(DRAFTS + "/preview", json=CHOICE).status_code == 403
        assert confirm(c, {"ticket": "z" * 32}).status_code == 403
        response = c.post(DRAFTS + "/template", json=CHOICE)
        assert response.status_code == 201
        draft = response.json()
        assert draft["model"] == "mock" and draft["cost_micro"] == 0
        assert draft["excerpts"][0]["text"] in draft["body"]
        assert draft["number"] == 1 and draft["latest"] == 2
        url = ROOT + "/documents/3/versions"
        assert c.post(url, files={"file": ("update.md", b"# Update")}).status_code == 201
    with workspace(Settings(tmp_path)) as c:
        assert c.get(DRAFTS + "/1").json() == dict(draft, latest=3)
        assert c.get(OTHER).json()["drafts"] == []
        assert c.get(OTHER + "/1").status_code == 404
        assert c.post(OTHER + "/template", json=CHOICE).status_code == 404
        assert c.get(DRAFTS).json()["budget"]["month"] == 0
    assert upstream["calls"] == []


def test_check_key_is_explicit_and_sends_no_product(live, upstream):
    upstream.update(result={"data": [{"id": "deepseek-flash"}]})
    assert live.get(DRAFTS).json()["enabled"]
    assert not upstream["calls"]
    result = live.post(DRAFTS + "/check-key", json={})
    assert result.json() == {"model": "deepseek-flash"}
    [request] = upstream["calls"]
    assert request.method == "GET" and str(request.url) == "https://api.deepseek.com/models"
    assert request.headers["authorization"] == "Bearer " + KEY
    assert not request.content
    assert not live.get(DRAFTS).json()["budget"]["today"]
    assert not live.get(DRAFTS).json()["drafts"]


def test_check_key_errors(live, upstream):
    upstream.update(result={"error": KEY}, status=401)
    result = live.post(DRAFTS + "/check-key", json={})
    assert result.status_code == 502 and "401" in result.text and KEY not in result.text
    upstream.update(result={"data": []}, status=200)
    assert "没有 DeepSeek Flash" in live.post(DRAFTS + "/check-key", json={}).text
    assert len(upstream["calls"]) == 2


@pytest.mark.parametrize(
    "patch",
    [
        {"blocks": []},
        {"blocks": [-1]},
        {"blocks": [True]},
        {"blocks": [3, 3]},
        {"blocks": [234]},
        {"blocks": list(range(6))},
        {"topic": " "},
        {"audience": "a" * 61},
        {"body": "override"},
        {"channel": "unknown"},
        {"document_id": 4},
        {"number": 77},
        {"number": 2**90},
        {"topic": "a\nb"},
    ],
)
def test_reject_invalid_selection(live, upstream, patch):
    for endpoint in ["/template", "/preview"]:
        r = live.post(DRAFTS + endpoint, json=CHOICE | patch)
        assert r.status_code in {404, 422}, r.text
    assert not upstream["calls"]


def test_bound_explicit_confirmation(live, upstream):
    p = preview(live)
    data = json.loads(p["messages"][1]["content"])
    version = live.get(ROOT + "/documents/3/versions/1").json()
    assert data["选段"] == [version["blocks"][3]["text"]]
    assert "guide.md" not in str(p) and KEY not in str(p)
    assert "虚构示例 · 产品手册" not in str(p)
    assert confirm(live, p, confirm_charge=False).status_code == 403
    assert confirm(live, p, confirm_charge="true").status_code == 422
    assert confirm(live, p, channel="X").status_code == 422
    assert confirm(live, p, path=OTHER).status_code == 409
    p = preview(live)
    assert not upstream["calls"]
    response = confirm(live, p)
    assert response.status_code == 201, response.text
    assert confirm(live, p).status_code == 409
    assert len(upstream["calls"]) == 1
    req = upstream["calls"][0]
    assert str(req.url) == "https://api.deepseek.com/chat/completions"
    assert req.headers["authorization"] == "Bearer " + KEY
    assert json.loads(req.content) == {
        "model": "deepseek-flash",
        "messages": p["messages"],
        "thinking": {"type": "disabled"},
        "max_tokens": 1200,
        "stream": False,
    }
    draft = response.json()
    assert draft["body"] == "示例正文"
    assert draft["input_tokens"] == 170 and draft["output_tokens"] == 50
    assert draft["cost_micro"] == 740
    assert draft["excerpts"][0]["line"] == version["blocks"][3]["line"]
    assert KEY not in response.text and "private reasoning" not in response.text
    desk = live.get(DRAFTS)
    assert KEY not in desk.text and desk.json()["budget"]["today"] == 740
    assert live.get(OTHER).json()["budget"]["month"] == 740
    assert live.get(OTHER + "/1").status_code == 404


def test_expired(live, monkeypatch, upstream):
    p = preview(live)
    monkeypatch.setattr(confirmations, "monotonic", lambda: float("inf"))
    assert confirm(live, p).status_code == 409
    assert not upstream["calls"]


@pytest.mark.parametrize("status", [301, 400, 401, 402, 403, 422, 429, 503, 200])
def test_provider_error_redaction_and_no_retry(live, upstream, status):
    upstream.update(status=status, result={"error": KEY})
    p = preview(live)
    response = confirm(live, p)
    assert response.status_code == 502 and KEY not in response.text
    assert confirm(live, p).status_code == 409
    assert len(upstream["calls"]) == 1
    desk = live.get(DRAFTS).json()
    assert not desk["drafts"]
    assert desk["budget"]["held"] == desk["budget"]["today"] == p["estimate_micro"]


def test_timeout(live, upstream):
    def timeout(request):
        raise httpx.ReadTimeout(KEY, request=request)

    upstream["handler"] = timeout
    response = confirm(live, preview(live))
    assert "超时" in response.text and KEY not in response.text
    assert len(upstream["calls"]) == 1


def test_incomplete_output_still_counts_usage(live, upstream):
    upstream["result"]["choices"][0]["finish_reason"] = "length"
    assert confirm(live, preview(live)).status_code == 502
    desk = live.get(DRAFTS).json()
    assert not desk["drafts"] and desk["budget"]["today"] == 740
    assert desk["budget"]["held"] == 0


def test_missing_usage_keeps_reservation(live, upstream):
    del upstream["result"]["usage"]
    p = preview(live)
    result = confirm(live, p)
    assert result.status_code == 201 and result.json()["input_tokens"] is None
    assert live.get(DRAFTS).json()["budget"]["held"] == p["estimate_micro"]


def test_budget_periods(live, monkeypatch, upstream):
    state = live.app.state
    state.settings = replace(state.settings, daily_budget=0)
    assert live.post(DRAFTS + "/preview", json=CHOICE).status_code == 409
    state.settings = replace(state.settings, daily_budget=100_000, monthly_budget=0)
    assert live.post(DRAFTS + "/preview", json=CHOICE).status_code == 409
    assert not upstream["calls"]
    state.settings = replace(state.settings, monthly_budget=100_000)
    monkeypatch.setattr(service, "timestamp", lambda: "2026-12-25T23:59:59+08:00")
    assert confirm(live, preview(live)).status_code == 201
    monkeypatch.setattr(service, "timestamp", lambda: "2026-12-26T00:00:00+08:00")
    usage = live.get(DRAFTS).json()["budget"]
    assert not usage["today"] and usage["month"] == 740
    monkeypatch.setattr(service, "timestamp", lambda: "2027-01-01T00:00:00+08:00")
    assert not live.get(DRAFTS).json()["budget"]["month"]


def test_atomic_reservations_and_replay(live, upstream):
    previous = preview(live)
    state = live.app.state
    state.settings = replace(state.settings, daily_budget=previous["estimate_micro"])
    # A change to the host limit invalidates any earlier consent. Race two
    # fresh tickets under a limit that covers exactly one full reservation.
    assert confirm(live, previous).status_code == 409
    assert not upstream["calls"]
    first, second = preview(live), preview(live)
    started, finish = Event(), Event()

    def wait_for_second(request):
        started.set()
        assert finish.wait(5)
        return httpx.Response(200, json=success())

    upstream["handler"] = wait_for_second
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(confirm, live, first)
        try:
            assert started.wait(5)
            assert confirm(live, first).status_code == 409
            assert confirm(live, second).status_code == 409
            assert not live.get(DRAFTS).json()["drafts"]
        finally:
            finish.set()
        assert pending.result().status_code == 201
    assert len(upstream["calls"]) == 1
    assert live.get(DRAFTS).json()["budget"]["held"] == 0


BATCH = {key: value for key, value in CHOICE.items() if key not in {"channel", "kind"}}
BATCH["targets"] = [
    {"channel": "小红书", "kind": "短帖"},
    {"channel": "抖音", "kind": "短帖"},
    {"channel": "B站", "kind": "短帖"},
    {"channel": "微信公众号", "kind": "短文"},
    {"channel": "X", "kind": "短帖"},
]


def test_batch_envelope_budget_and_exact_requests(live, upstream):
    prefix = DRAFTS + "/batch"

    def quote():
        return live.post(prefix + "/preview", json=BATCH).json()

    p = quote()
    assert len(p["additional"]) == 4
    assert p["estimate_micro"] > preview(live)["estimate_micro"] * 4
    assert confirm(live, p).status_code == 409
    assert confirm(live, preview(live), path=prefix).status_code == 409
    p = quote()
    state = live.app.state
    original = state.settings
    state.settings = replace(original, daily_budget=p["estimate_micro"] - 1)
    assert confirm(live, p, path=prefix).status_code == 409
    assert live.post(prefix + "/preview", json=BATCH).status_code == 409
    assert not upstream["calls"]
    state.settings = original
    p = quote()
    assert confirm(live, p, path=prefix, confirm_charge=False).status_code == 403
    result = confirm(live, p, path=prefix).json()
    assert confirm(live, p, path=prefix).status_code == 409
    assert len(result["drafts"]) == 5 and not result["error"]
    assert [json.loads(req.content)["messages"] for req in upstream["calls"]] == [
        p["messages"],
        *p["additional"],
    ]
    data = live.get(ROOT + "/review").json()
    assert len(data["cards"]) == 5 and data["estimated_micro"] == 3700
    assert all(c["status"] == "draft" and c["topic_id"] == 1 for c in data["cards"])


def test_batch_partial_failure_and_release(live, upstream):
    def handler(request):
        if len(upstream["calls"]) == 2:
            return httpx.Response(429, json={"error": KEY})
        return httpx.Response(200, json=success())

    upstream["handler"] = handler
    prefix = DRAFTS + "/batch"
    p = live.post(prefix + "/preview", json=BATCH).json()
    result = confirm(live, p, path=prefix).json()
    assert len(result["drafts"]) == 1 and result["skipped"] == 3 and len(upstream["calls"]) == 2
    assert KEY not in result["error"] and "抖音" in result["error"]
    usage = live.get(DRAFTS).json()["budget"]
    assert 0 < usage["held"] < p["estimate_micro"] / 2
    assert usage["today"] == 740 + usage["held"]
    assert len(live.get(ROOT + "/review").json()["cards"]) == 1
