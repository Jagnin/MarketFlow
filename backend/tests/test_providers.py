"""Provider routing through real HTTP endpoints and a disposable, offline transport."""

import json

import httpx2 as httpx
import pytest
import test_planning as planning
import test_writing as writing
from test_jobs import PAIR, finished, submit
from test_system_settings import URL, update
from test_writing import CHOICE, DRAFTS, confirm, preview, workspace
from test_writing import upstream as upstream

from app import config

KIMI = "https://api.moonshot.cn/v1"
CUSTOM = "https://example.invalid/v1"
LOCAL = "http://127.0.0.1:11434/v1"
ENV = {
    "MARKETFLOW_GENERATOR": "kimi",
    "MARKETFLOW_PROVIDERS": "compatible,local,deepseek",
    "MARKETFLOW_LOCAL_ART": "off",
    "DEEPSEEK_API_KEY": "test-fixture-deepseek",
    "KIMI_API_KEY": "test-fixture-kimi",
    "KIMI_MODEL": "kimi-k2.5",
    "KIMI_INPUT_RATE": "1.20",
    "KIMI_OUTPUT_RATE": "3.40",
    "COMPATIBLE_API_KEY": "test-fixture-compatible",
    "COMPATIBLE_BASE_URL": CUSTOM,
    "COMPATIBLE_MODEL": "studio-chat",
    "COMPATIBLE_INPUT_RATE": "2.50",
    "COMPATIBLE_OUTPUT_RATE": "6.50",
    "LOCAL_BASE_URL": LOCAL,
    "LOCAL_MODEL": "demo-local",
}
KEYS = [value for name, value in ENV.items() if name.endswith("_API_KEY")]


@pytest.fixture
def configure(tmp_path, monkeypatch, upstream):
    # Exercise the production loader without consulting the operator's files or credentials.
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for key in list(config.os.environ):
        if key.startswith(("MARKETFLOW_", "KIMI_", "DEEPSEEK_", "COMPATIBLE_")) or key in ENV:
            monkeypatch.delenv(key)

    def write(**changes):
        values = ENV | changes
        (tmp_path / ".env").write_text(
            "".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8"
        )

    write()
    return write


@pytest.fixture
def client(configure):
    with workspace(None) as web:
        yield web


def test_inventory_and_model_check_require_explicit_current_consent(client, upstream):
    snapshot = client.get(URL).json()
    inventory = {p["id"]: p for p in snapshot["providers"]}
    assert set(inventory) == {"mock", "deepseek", "kimi", "compatible", "local"}
    assert all(item["configured"] for item in inventory.values())
    assert snapshot["effective"]["generator"] == "kimi"
    assert snapshot["effective"]["planning_generator"] is None
    assert inventory["local"]["local"] and not inventory["kimi"]["local"]
    assert inventory["kimi"]["input_rate"] == 1.2 and inventory["kimi"]["output_rate"] == 3.4
    assert all(key not in str(snapshot) for key in KEYS)

    # Inspecting a provider other than the selected one must not switch generation.
    path = URL + "/providers/compatible/check"
    consent = {"confirmed": True, "version": snapshot["version"]}
    assert client.post(path, json=consent | {"confirmed": False}).status_code in (403, 422)
    assert client.post(path, json=consent | {"confirmed": 1}).status_code == 422
    assert client.post(path, json=consent | {"url": LOCAL}).status_code == 422
    assert client.post(path, json=consent | {"version": "stale"}).status_code == 409
    # Legacy checks only ever consented to contacting DeepSeek.
    assert client.post(DRAFTS + "/check-key", json={}).status_code == 403
    assert not upstream["calls"]
    upstream.update(result={"data": [{"id": "studio-chat"}, {"id": "unrelated-model"}]})
    result = client.post(path, json=consent)
    assert result.status_code == 200 and result.json() == {"model": "studio-chat"}
    [request] = upstream["calls"]
    assert request.method == "GET" and str(request.url) == CUSTOM + "/models"
    assert request.headers["authorization"] == "Bearer " + ENV["COMPATIBLE_API_KEY"]
    assert not request.content
    assert client.get(URL).json()["effective"] == snapshot["effective"]


def test_model_check_consent_is_bound_to_the_displayed_destination(client, configure, upstream):
    snapshot = client.get(URL).json()
    configure(COMPATIBLE_BASE_URL="https://other.invalid/v1")
    path = URL + "/providers/compatible/check"
    consent = {"confirmed": True, "version": snapshot["version"]}
    assert client.post(path, json=consent).status_code == 409
    assert not upstream["calls"]


def test_switch_isolates_credentials_and_shares_costs_without_blocking_local(
    client, upstream, tmp_path
):
    expected = [
        # The fake transport returns 170 input and 50 output tokens for every request.
        ("kimi", KIMI, "kimi-k2.5", 374),
        ("compatible", CUSTOM, "studio-chat", 750),
        ("local", LOCAL, "demo-local", 0),
    ]
    total = 0
    for index, (provider, destination, model, cost) in enumerate(expected):
        limits = {"daily_limit": 0, "monthly_limit": 0} if provider == "local" else {}
        saved = update(client, generator=provider, **limits)
        assert saved["budget"]["month"] == total
        desk = client.get(DRAFTS).json()
        quote = preview(client)
        assert quote["provider"] == desk["provider"]
        assert quote["provider"]["id"] == provider and quote["provider"]["model"] == model
        assert quote["provider"]["destination"] == destination
        assert (quote["estimate_micro"] > 0) == (provider != "local")
        assert confirm(client, quote, confirm_charge=False).status_code == 403
        assert len(upstream["calls"]) == index
        result = confirm(client, quote)
        assert result.status_code == 201, result.text
        assert confirm(client, quote).status_code == 409
        assert result.json()["model"] == f"{provider}:{model}"
        assert result.json()["cost_micro"] == cost
        assert len(upstream["calls"]) == index + 1
        sent = upstream["calls"][-1]
        assert str(sent.url) == destination + "/chat/completions"
        body = json.loads(sent.content)
        assert body["model"] == model and body["messages"] == quote["messages"]
        assert body["max_tokens"] == quote["max_tokens"] and body["stream"] is False
        if provider == "local":
            assert "authorization" not in sent.headers
        else:
            assert sent.headers["authorization"] == "Bearer " + ENV[f"{provider.upper()}_API_KEY"]
        assert all(key not in str((saved, desk, quote, result.text, body)) for key in KEYS)
        total += cost
    budget = client.get(writing.OTHER).json()["budget"]
    assert budget["today"] == budget["month"] == total and budget["held"] == 0
    # The cloud route is still subject to the zero budget.
    update(client, generator="kimi")
    assert client.post(DRAFTS + "/preview", json=CHOICE).status_code == 409
    assert len(upstream["calls"]) == 3
    report = client.post(URL + "/logs/report", json={"confirmed": True})
    assert report.status_code == 200
    data = tmp_path / "var"
    stored = b"".join(file.read_bytes() for file in data.rglob("*.sqlite3*"))
    assert stored
    for key in KEYS:
        assert key not in report.text
        assert key.encode() not in stored


def test_environment_changes_require_fresh_preview(client, configure, upstream):
    update(client, generator="compatible")
    for key, value in [
        ("COMPATIBLE_BASE_URL", "https://other.invalid/v1"),
        ("COMPATIBLE_MODEL", "other-model"),
        ("COMPATIBLE_API_KEY", "other-test-fixture"),
        ("COMPATIBLE_INPUT_RATE", "1.25"),
        ("COMPATIBLE_OUTPUT_RATE", "1.25"),
    ]:
        configure()
        quote = preview(client)
        configure(**{key: value})
        assert confirm(client, quote).status_code == 409, key
    assert not upstream["calls"]


def test_switch_back_still_invalidates_writing_and_planning_tickets(client, upstream):
    assert client.post(DRAFTS + "/template", json=CHOICE).status_code == 201
    article, plan = preview(client), planning.preview(client)
    assert article["provider"]["id"] == plan["provider"]["id"] == "kimi"
    update(client, generator="local")
    update(client, generator="kimi")
    assert confirm(client, article).status_code == 409
    assert planning.confirm(client, plan).status_code == 409
    assert not upstream["calls"]


def test_host_change_stops_remaining_batch_before_sending_another_draft(
    client, configure, upstream
):
    def respond(_request):
        # Simulate an operator changing the gateway just as the first request returns.
        configure(COMPATIBLE_BASE_URL="https://other.invalid/v1")
        return httpx.Response(200, json=writing.success())

    update(client, generator="compatible")
    upstream["handler"] = respond
    path = DRAFTS + "/batch"
    quote = client.post(path + "/preview", json=PAIR).json()
    payload = {"ticket": quote["ticket"], "confirm_charge": True}
    job = submit(client, path + "/confirm", payload)
    finished(client, job, "writing", "partial")
    result = client.get(job + "/result").json()
    assert result["skipped"] == len(result["drafts"]) == 1
    budget = client.get(URL).json()["budget"]
    assert budget["today"] == 750 and budget["held"] == 0
    [sent] = upstream["calls"]
    assert str(sent.url) == CUSTOM + "/chat/completions"


def test_revoked_planning_provider_never_falls_back_to_paid_writer(client, configure, upstream):
    update(client, planning_generator="compatible")
    assert client.post(DRAFTS + "/template", json=CHOICE).status_code == 201
    quote = planning.preview(client)
    assert quote["provider"]["id"] == "compatible"
    configure(MARKETFLOW_PROVIDERS="local,deepseek")
    assert client.get(DRAFTS).json()["provider"]["id"] == "kimi"
    assert not client.get(planning.PLAN).json()["enabled"]
    assert planning.confirm(client, quote).status_code in (403, 409)
    assert client.post(planning.PLAN + "/preview", json=planning.BRIEF).status_code == 403
    assert not upstream["calls"]


def test_background_planning_can_use_its_own_provider_while_writing_uses_templates(
    client, upstream
):
    update(client, generator="mock", planning_generator="compatible")
    assert client.post(DRAFTS + "/template", json=CHOICE).status_code == 201
    assert not client.get(DRAFTS).json()["enabled"]
    assert client.post(DRAFTS + "/preview", json=CHOICE).status_code == 403
    studio = client.get(planning.PLAN).json()
    quote = planning.preview(client)
    assert studio["enabled"] and studio["provider"] == quote["provider"]
    assert quote["provider"]["id"] == "compatible" and not upstream["calls"]
    pages = [planning.COVER, planning.PAGE]
    upstream["result"]["choices"][0]["message"]["content"] = json.dumps({"pages": pages})
    payload = {"ticket": quote["ticket"], "confirm_charge": True}
    path = submit(client, planning.PLAN + "/confirm", payload)
    finished(client, path, "plan")
    suggestion = client.get(path + "/result").json()
    assert suggestion["pages"] == pages and suggestion["model"] == "compatible:studio-chat"
    assert suggestion["cost_micro"] == client.get(DRAFTS).json()["budget"]["today"] == 750
    assert client.get(planning.PLAN).json()["plan"] is None
    [sent] = upstream["calls"]
    assert str(sent.url) == CUSTOM + "/chat/completions"
    assert sent.headers["authorization"] == "Bearer " + ENV["COMPATIBLE_API_KEY"]
    assert json.loads(sent.content)["messages"] == quote["messages"]
