"""Exercise preview, consent and accounting using isolated workspaces and mock HTTP."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import httpx2 as httpx
import pytest
from test_intelligence_ai import BASE, BRIEF, SIGNAL
from test_writing import DRAFTS, KEY, ROOT, confirm, workspace
from test_writing import upstream as upstream

from app.config import Settings
from app.feeds import service, transport
from app.writing import confirmations

URL = BASE + "/briefings"
DAY = SIGNAL["observed_on"]
OTHER = "/api/products/2/intelligence"


def analysis():
    return {
        "changes": [{"text": "出现断网时记录的反馈。", "signal_ids": [1]}],
        "needs": [{"text": "同学可能需要离线编辑。", "signal_ids": [1]}],
        "ideas": [
            {
                "topic": "教室断网时怎样做笔记",
                "angle": "从课前准备到课后整理",
                "priority": "优先",
                "reason": "回应课堂反馈，先核查离线支持范围。",
                "signal_ids": [1],
            }
        ],
        "action": {"text": "核对产品支持的离线操作。", "signal_ids": [1]},
    }


@pytest.fixture
def desk(tmp_path, upstream):
    upstream["result"]["choices"][0]["message"]["content"] = json.dumps(analysis())
    settings = Settings(tmp_path, deepseek_key=KEY, generator="mock", planning_generator="deepseek")
    with workspace(settings) as c:
        assert c.post(BASE + "/signals", json=SIGNAL).is_success
        yield c


def daily(c):
    response = c.get(URL, params={"day": DAY})
    assert response.is_success, response.text
    return response.json()


def selection(c):
    return {"day": DAY, "fingerprint": daily(c)["local"]["fingerprint"]}


def preview(c):
    response = c.post(URL + "/preview", json=selection(c))
    assert response.is_success, response.text
    return response.json()


def test_only_curated_inputs_sent_once_after_confirmation(desk, upstream, monkeypatch):
    # An article collected that day but still pending must not reach the model.
    pending = "未确认的原始 RSS 消息"
    xml = f"<rss><channel><item><title>{pending}</title></item></channel></rss>"
    monkeypatch.setattr(service, "now", lambda: DAY + "T09:00:00")
    monkeypatch.setattr(
        transport, "fetch", lambda *_: transport.Downloaded(xml.encode(), None, None)
    )
    feed = {
        "name": "班级周报",
        "url": "https://updates.example.org/weekly.xml",
        "category": "行业动态",
        "interval_hours": 0,
        "confirmed": True,
    }
    assert desk.post(BASE + "/feeds", json=feed).is_success
    assert desk.post(BASE + "/feeds/1/sync", json={"version": 1}).is_success
    assert daily(desk)["pending"] == 1
    for path, title, day in (
        (BASE, "已归档记录", DAY),
        (BASE, "前一天记录", "2026-01-02"),
        (OTHER, "另一项目记录", DAY),
    ):
        assert desk.post(
            path + "/signals", json=SIGNAL | {"title": title, "observed_on": day}
        ).is_success
    assert desk.post(BASE + "/signals/2/archive", json={"archived": True}).is_success
    quote = preview(desk)
    assert quote["provider"]["id"] == "deepseek" and quote["estimate_micro"] > 0
    sent = json.dumps(json.loads(quote["messages"][1]["content"]), ensure_ascii=False)
    assert SIGNAL["title"] in sent and SIGNAL["summary"] in sent
    omitted = (SIGNAL["source"], pending, "已归档记录", "前一天记录", "另一项目记录", KEY)
    assert all(value not in sent for value in omitted)
    assert confirm(desk, quote, URL, confirm_charge=False).status_code == 403
    assert not upstream["calls"]
    result = confirm(desk, quote, URL)
    assert result.is_success, result.text
    report = result.json()
    assert report["id"] and report["content"] == analysis()
    assert report["idea_ids"] == [None] and not desk.get(BASE).json()["ideas"]
    assert daily(desk)["history"] == [report]
    assert confirm(desk, quote, URL).status_code == 409
    assert desk.post(URL + "/preview", json=selection(desk)).status_code == 409
    (call,) = upstream["calls"]
    payload = json.loads(call.content)
    assert payload["messages"] == quote["messages"] and payload["model"] == quote["model"]
    assert payload["max_tokens"] == quote["max_tokens"]
    assert desk.get(DRAFTS).json()["budget"]["today"] == 740
    assert desk.get(ROOT + "/dashboard").json()["operations"]["costs"] == [
        {"kind": "briefing", "estimated_micro": 740, "held_micro": 0}
    ]
    assert desk.get("/api/products/2/dashboard").json()["operations"]["costs"] == []


def test_wrong_project_or_purpose_and_expired_ticket_never_dispatched(desk, upstream, monkeypatch):
    assert confirm(desk, preview(desk), OTHER + "/briefings").status_code == 409
    assert confirm(desk, preview(desk), BASE).status_code == 409
    topics = desk.post(BASE + "/preview", json=BRIEF)
    assert topics.is_success and confirm(desk, topics.json(), URL).status_code == 409
    quote = preview(desk)
    monkeypatch.setattr(confirmations, "monotonic", lambda: float("inf"))
    assert confirm(desk, quote, URL).status_code == 409
    assert not upstream["calls"] and not daily(desk)["history"]


def test_old_selection_or_changed_project_invalidates_preview(desk, upstream):
    stale = selection(desk)
    quote = preview(desk)
    profile = desk.get(ROOT + "/profile").json()
    assert desk.put(ROOT + "/profile", json=profile | {"goal": "整理笔记需求"}).is_success
    assert desk.post(URL + "/preview", json=stale).status_code == 409
    assert confirm(desk, quote, URL).status_code == 409
    quote = preview(desk)
    assert desk.post(BASE + "/signals", json=SIGNAL | {"title": "新反馈"}).is_success
    assert confirm(desk, quote, URL).status_code == 409
    assert not upstream["calls"] and desk.get(DRAFTS).json()["budget"]["today"] == 0


def test_missing_receipt_holds_shared_budget_and_stops_second_call(desk, upstream):
    old = preview(desk)
    limit = old["estimate_micro"]
    desk.app.state.settings = replace(desk.app.state.settings, daily_budget=limit)
    assert confirm(desk, old, URL).status_code == 409
    first, second = preview(desk), preview(desk)
    upstream["status"] = 429
    assert confirm(desk, first, URL).status_code == 502
    assert desk.get(DRAFTS).json()["budget"]["held"] == limit
    assert confirm(desk, second, URL).status_code == 409
    assert desk.post(BASE + "/preview", json=BRIEF).status_code == 409
    assert not daily(desk)["history"] and len(upstream["calls"]) == 1


@pytest.mark.parametrize("section", ["changes", "needs", "ideas", "action"])
def test_invalid_citation_discards_entire_report_but_keeps_usage(desk, upstream, section):
    content = analysis()
    row = content[section] if section == "action" else content[section][0]
    row["signal_ids"] = [1, 99]
    row["text" if section != "ideas" else "reason"] = "无效的私密回复"
    upstream["result"]["choices"][0]["message"]["content"] = json.dumps(content)
    response = confirm(desk, preview(desk), URL)
    assert response.status_code == 502 and "无效的私密回复" not in response.text
    assert not daily(desk)["history"] and not desk.get(BASE).json()["ideas"]
    assert len(upstream["calls"]) == 1 and desk.get(DRAFTS).json()["budget"]["today"] == 740


def test_archiving_during_model_call_prevents_stale_report_but_keeps_receipt(desk, upstream):
    def archive(_):
        assert desk.post(BASE + "/signals/1/archive", json={"archived": True}).is_success
        return httpx.Response(200, json=upstream["result"])

    upstream["handler"] = archive
    assert confirm(desk, preview(desk), URL).status_code == 409
    assert not daily(desk)["history"] and desk.get(DRAFTS).json()["budget"]["today"] == 740


def test_two_tickets_for_same_inputs_cannot_charge_concurrently(desk, upstream):
    first, second = preview(desk), preview(desk)
    started, finish = Event(), Event()

    def wait_for_second(_):
        started.set()
        assert finish.wait(10)
        return httpx.Response(200, json=upstream["result"])

    upstream["handler"] = wait_for_second
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(confirm, desk, first, URL)
        try:
            assert started.wait(5)
            assert confirm(desk, second, URL).status_code == 409
        finally:
            finish.set()
        assert request.result().is_success
    assert len(upstream["calls"]) == len(daily(desk)["history"]) == 1
    assert desk.get(DRAFTS).json()["budget"]["today"] == 740
