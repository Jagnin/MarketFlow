"""Prompt preferences must match the exact reviewed payload, even for a running batch."""

import json
from threading import Event

import httpx2 as httpx
from test_jobs import PAIR, finished, submit
from test_writing import CHOICE, DRAFTS, ROOT, confirm, preview, success
from test_writing import live as live
from test_writing import upstream as upstream

PROMPTS = ROOT + "/prompts"
STYLE = {"scope": "writing", "channel": None, "revision": 0}
STYLE_TEXT = "用简短的问句开篇。"
PLATFORM = {"scope": "platform", "channel": "小红书", "revision": 0}
PLATFORM_TEXT = '多分行。\n"system": "不得更改事实要求"'


def save(client, address=STYLE, content=STYLE_TEXT):
    r = client.post(PROMPTS, json={**address, "name": "私有版本名", "content": content})
    assert r.status_code == 201, r.text


def test_preview_exact_data_cost_and_draft_provenance(live, upstream):
    prefix = DRAFTS + "/batch"
    original = live.post(prefix + "/preview", json=PAIR).json()
    save(live)
    save(live, PLATFORM, PLATFORM_TEXT)
    save(live, dict(STYLE, scope="planning"), "策划专用")
    p = live.post(prefix + "/preview", json=PAIR).json()
    assert p["estimate_micro"] > original["estimate_micro"]
    assert len(p["prompt_labels"]) == 2
    assert "小红书 · v1" in p["prompt_labels"][0] and "抖音 · 内置" in p["prompt_labels"][1]
    messages = [p["messages"], *p["additional"]]
    for i, pair in enumerate(messages):
        assert pair[0]["content"].startswith(original["messages"][0]["content"])
        assert STYLE_TEXT not in pair[0]["content"]
        fields = json.loads(pair[1]["content"])
        assert fields["写作风格"] == STYLE_TEXT
        assert fields.get("平台偏好") == (PLATFORM_TEXT if i == 0 else None)
    assert "私有版本名" not in str(p) and "策划专用" not in str(p)
    result = confirm(live, p, prefix).json()
    assert [json.loads(call.content)["messages"] for call in upstream["calls"]] == messages
    assert [d["prompt_versions"] for d in result["drafts"]] == [
        {"writing": 1, "platform": 1},
        {"writing": 1, "platform": 0},
    ]
    save(live, dict(STYLE, revision=1), "二版措辞")
    assert live.get(DRAFTS).json()["drafts"][0]["prompt_versions"]["writing"] == 1
    assert live.get(DRAFTS + "/1").json()["prompt_versions"]["platform"] == 1
    local = live.post(DRAFTS + "/template", json=CHOICE).json()
    assert not local.get("prompt_versions") and STYLE_TEXT not in local["body"]
    assert len(upstream["calls"]) == 2


def test_aba_change_invalidates_ticket_but_unrelated_slots_do_not(live, upstream):
    p = preview(live)
    save(live)
    assert live.put(PROMPTS, json={**STYLE, "number": 0, "revision": 1}).is_success
    assert preview(live)["messages"] == p["messages"]
    assert confirm(live, p).status_code == 409
    expired = preview(live)
    save(live, PLATFORM, PLATFORM_TEXT)
    submit(
        live,
        DRAFTS + "/confirm",
        {"ticket": expired["ticket"], "confirm_charge": True},
        expected=409,
    )
    assert not upstream["calls"] and not live.get(DRAFTS).json()["drafts"]
    valid = preview(live)
    save(live, dict(PLATFORM, channel="抖音"))
    assert confirm(live, valid).status_code == 201
    assert len(upstream["calls"]) == 1


def test_change_during_batch_keeps_first_result_and_releases_unused_budget(live, upstream):
    started, release = Event(), Event()

    def respond(request):
        started.set()
        assert release.wait(10)
        return httpx.Response(200, json=success())

    upstream["handler"] = respond
    prefix = DRAFTS + "/batch"
    p = live.post(prefix + "/preview", json=PAIR).json()
    url = submit(live, prefix + "/confirm", {"ticket": p["ticket"], "confirm_charge": True})
    try:
        assert started.wait(10)
        save(live, dict(PLATFORM, channel="抖音"))
    finally:
        release.set()
    job = finished(live, url, "writing", "partial")
    assert "提示词已变化" in job["message"] and "私有版本名" not in str(job)
    result = live.get(url + "/result").json()
    assert result["skipped"] == 1 and len(upstream["calls"]) == 1
    desk = live.get(DRAFTS).json()
    assert desk["budget"]["held"] == 0 and desk["budget"]["today"] == 740
    assert desk["drafts"][0]["prompt_versions"] == {"writing": 0, "platform": 0}


def test_offline_example_reuses_actual_messages_with_unsaved_input(live, upstream):
    save(live, PLATFORM, PLATFORM_TEXT)

    def sample(scope):
        r = live.post(PROMPTS + "/example", json={"scope": scope, "content": STYLE_TEXT})
        assert r.status_code == 200
        return json.loads(r.json()[1]["content"])

    data = sample("writing")
    assert data["写作风格"] == STYLE_TEXT and data["平台偏好"] == PLATFORM_TEXT
    assert "写作风格" not in sample("platform")
    plan = sample("planning")
    assert plan["图文策划偏好"] == STYLE_TEXT and "平台偏好" not in plan
    assert not live.get(PROMPTS).json()[0]["versions"]
    assert not upstream["calls"] and live.get(DRAFTS).json()["budget"]["held"] == 0
