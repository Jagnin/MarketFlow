"""Configuration, credential boundaries and conservative cloud accounting."""

import httpx2 as httpx
import pytest
from test_jobs import PAIR
from test_providers import CUSTOM, ENV, KEYS
from test_providers import client as client
from test_providers import configure as configure
from test_system_settings import URL, update
from test_writing import DRAFTS, confirm, preview, success
from test_writing import upstream as upstream

from app.providers import configuration
from app.providers.client import MAX_RESPONSE


@pytest.mark.parametrize(
    ("local", "url"),
    [
        (True, "http://192.168.1.1:9000/v1"),
        (True, "http://localhost:8000/v1"),
        (True, "http://127.0.0.1:65536/v1"),
        (True, "http://127.0.0.1:0/v1"),
        (True, "http://127.0.0.1:80@outside.invalid/v1"),
        (False, "http://example.invalid/v1"),
        (False, "https://example.invalid:443/v1"),
        (False, "https://example.invalid/v1?token=secret"),
        (False, "https://example.invalid/v1#fragment"),
        (False, "https://user:password@example.invalid/v1"),
        (False, "https://127.0.0.1/v1"),
        (False, "https://example.invalid/other/v1"),
        (False, "https://example.invalid\\@host.invalid/v1"),
    ],
)
def test_only_canonical_destinations_allowed(local, url):
    assert not configuration.endpoint(url, local)


@pytest.mark.parametrize("rate", ["0", "NaN", "-1.0", "1.234", "2e3", "1000000", ""])
def test_invalid_or_absent_rates_never_enable_unpriced_cloud_calls(rate):
    _, _, providers = configuration.load_profiles(ENV | {"KIMI_OUTPUT_RATE": rate})
    kimi, compatible, local = providers
    assert not kimi.enabled and not kimi.key and kimi.problem
    assert compatible.enabled and local.enabled


def test_profiles_require_host_authorization_and_hide_misplaced_keys(client, configure, upstream):
    configure(MARKETFLOW_GENERATOR="mock", MARKETFLOW_PROVIDERS="")
    state = client.get(URL).json()
    assert [p["id"] for p in state["providers"] if p["configured"]] == ["mock"]
    body = {"confirmed": True, "version": state["version"]}
    for name in ("mock", "deepseek", "kimi", "compatible", "local"):
        assert client.post(f"{URL}/providers/{name}/check", json=body).status_code == 403
    configure(LOCAL_MODEL=KEYS[0], KIMI_MODEL=KEYS[1], COMPATIBLE_MODEL="C:/private/file")
    state = client.get(URL).json()
    assert [p["id"] for p in state["providers"] if p["configured"]] == ["mock", "deepseek"]
    assert not any(value in str(state) for value in [*KEYS, "private/file"])
    assert not upstream["calls"]


def test_failed_checks_do_not_follow_redirects_or_fall_back(client, upstream):
    state = client.get(URL).json()
    body = {"confirmed": True, "version": state["version"]}
    upstream["handler"] = lambda _: httpx.Response(
        307, headers={"Location": "https://other.invalid/v1"}, content=KEYS[2]
    )
    result = client.post(URL + "/providers/compatible/check", json=body)
    assert result.status_code == 502 and KEYS[2] not in result.text
    assert client.post(DRAFTS + "/check-key", json={}).status_code == 403
    [request] = upstream["calls"]
    assert str(request.url) == CUSTOM + "/models"


def test_incomplete_or_sensitive_reply_never_becomes_a_draft(client, upstream):
    update(client, generator="compatible")
    response = success()
    response["choices"][0]["message"]["content"] = "Bearer " + KEYS[2]
    upstream["result"] = response
    assert confirm(client, preview(client)).status_code == 502
    upstream["handler"] = lambda _: httpx.Response(200, content=b" " * (MAX_RESPONSE + 1))
    quote = preview(client)
    failure = confirm(client, quote)
    assert failure.status_code == 502 and len(upstream["calls"]) == 2
    desk = client.get(DRAFTS).json()
    assert not desk["drafts"] and desk["budget"]["held"] == quote["estimate_micro"]
    assert not any(key in str((desk, failure.text)) for key in KEYS)


def test_overrun_stops_batch_and_releases_unsent_reservations(client, upstream):
    path = DRAFTS + "/batch"
    quote = client.post(path + "/preview", json=PAIR).json()
    upstream["result"]["usage"] = {"prompt_tokens": 100_000, "completion_tokens": 1}
    result = confirm(client, quote, path=path).json()
    assert "超过本次预留" in result["error"] and result["skipped"] == 1
    assert len(upstream["calls"]) == len(result["drafts"]) == 1
    budget = client.get(URL).json()["budget"]
    assert budget["today"] == 120004 and budget["held"] == 0
    assert budget["today"] > quote["estimate_micro"]
