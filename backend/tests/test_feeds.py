"""Exercise subscriptions through the local HTTP API. Only feed I/O is replaced."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import create_autospec

import pytest
from test_library import BASE, product, workspace
from test_library import client as client

from app.feeds import transport
from app.feeds.transport import Downloaded, FeedError

PROJECT = BASE + "/1"
DESK = PROJECT + "/intelligence"
FEEDS = DESK + "/feeds"
OTHER = BASE + "/2/intelligence/feeds"
SOURCE = {
    "name": "松页动态",
    "url": "https://updates.example.org/notes.xml",
    "category": "产品更新",
    "interval_hours": 0,
    "confirmed": True,
}
VERSION = {"version": 1}
SAVE = {"category": "竞品观察", "state": "saved"}
LINK = "https://notes.example.org/articles/"
DATE = "Wed, 01 Jan 2025 21:00:00 GMT"


def article(number=1, *, guid=None):
    uid = guid or f"post-{number}"
    return (
        f"<item><guid isPermaLink='false'>{uid}</guid><title>更新 {number}</title>"
        f"<link>{LINK}{number}</link><pubDate>{DATE}</pubDate>"
        "<description>支持离线笔记。</description></item>"
    )


def rss(*entries, etag=None, modified=None):
    xml = f"<rss version='2.0'><channel><title>动态</title>{''.join(entries)}</channel></rss>"
    return Downloaded(xml.encode(), etag, modified)


@pytest.fixture(autouse=True)
def download(monkeypatch):
    stub = create_autospec(transport.fetch, return_value=rss(article()))
    monkeypatch.setattr(transport, "fetch", stub)
    return stub


def create(c, root=FEEDS, **changes):
    settings = SOURCE | changes
    response = c.post(root, json=settings)
    assert response.status_code == 201, response.text
    feeds = c.get(root).json()["feeds"]
    feed = next(f for f in feeds if f["url"] == settings["url"])
    assert feed["last_checked_at"] is None and not feed["fetching"]
    assert feed["last_error"] is None and not feed["paused"]
    return f"{root}/{feed['id']}"


def collect(c, path, version=1):
    response = c.post(path + "/sync", json={"version": version})
    assert response.status_code == 200, response.text
    assert response.json() == {"ok": True}


def test_explicit_consent_validated_settings_and_stale_windows(client, download):
    product(client)
    for invalid in [
        {"name": " "},
        {"name": "x" * 41},
        {"url": "http://updates.example.org/feed"},
        {"url": "https://user:fictional@updates.example.org/feed"},
        {"category": "未知"},
        {"interval_hours": 2},
        {"product_id": 2},
    ]:
        result = client.post(FEEDS, json=SOURCE | invalid)
        assert result.status_code == 422 and "fictional" not in result.text
    no = {"confirmed": False}
    assert client.post(FEEDS, json=SOURCE | no).status_code in (403, 422)
    assert client.get(FEEDS).json()["feeds"] == []
    path = create(client)
    duplicate = SOURCE | {"name": "重复地址", "url": "https://UPDATES.example.org:443/notes.xml"}
    assert client.post(FEEDS, json=duplicate).status_code == 409
    assert client.get(FEEDS).json()["feeds"][0]["next_at"] is None
    settings = {
        "version": 1,
        "name": "课堂反馈",
        "category": "用户需求",
        "interval_hours": 6,
        "paused": True,
    }
    assert client.post(path + "/settings", json=settings).status_code == 403
    settings["confirmed"] = True
    assert client.post(path + "/settings", json=settings).is_success
    assert client.post(path + "/settings", json=settings).status_code == 409
    assert client.post(path + "/delete", json=VERSION | {"confirmed": True}).status_code == 409
    assert client.post(path + "/sync", json={"version": 2}).status_code == 409
    (paused,) = client.get(FEEDS).json()["feeds"]
    assert paused["version"] == 2 and paused["paused"] and paused["next_at"] is None
    resume = settings | {"version": 2, "paused": False}
    assert client.post(path + "/settings", json=resume).is_success
    assert client.post(path + "/sync", json=VERSION).status_code == 409
    assert client.post(path + "/delete", json={"version": 3, **no}).status_code in (403, 422)
    download.assert_not_called()
    collect(client, path, 3)
    data = client.get(FEEDS).json()
    (feed,) = data["feeds"]
    assert feed["name"] == "课堂反馈" and feed["next_at"] > feed["last_checked_at"]
    assert data["items"][0]["category"] == "用户需求"
    download.assert_called_once()


def test_inbox_decisions_persist_and_deleting_subscription_preserves_evidence(tmp_path):
    with workspace(tmp_path) as c:
        product(c)
        path = create(c)
        collect(c, path)
        data = c.get(FEEDS).json()
        assert data["counts"] == {"pending": 1, "saved": 0, "dismissed": 0}
        (item,) = data["items"]
        assert item["category"] == SOURCE["category"] and item["signal_id"] is None
        assert item["published_on"] == "2025-01-02" and item["link"] == LINK + "1"
        assert c.get(DESK).json()["signals"] == []
        change = f"{FEEDS}/items/{item['id']}/state"
        dismiss = SAVE | {"state": "dismissed"}
        assert c.post(change, json=dismiss).is_success
        assert c.post(change, json=SAVE).status_code == 409
        assert c.get(FEEDS).json()["total"] == 0
    with workspace(tmp_path) as c:
        collect(c, path)
        data = c.get(FEEDS + "?state=dismissed").json()
        assert data["counts"] == {"pending": 0, "saved": 0, "dismissed": 1}
        assert data["items"][0]["id"] == item["id"]
        assert c.post(change, json=SAVE | {"state": "pending"}).is_success
        assert c.post(change, json=SAVE | {"category": "未知"}).status_code == 422
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = list(pool.map(lambda _: c.post(change, json=SAVE), range(2)))
        assert sorted(r.status_code for r in attempts) == [200, 409]
        assert c.post(change, json=dismiss).status_code == 409
        (saved,) = c.get(FEEDS + "?state=saved").json()["items"]
        overview = c.get(DESK).json()
        (signal,) = overview["signals"]
        assert signal["id"] == saved["signal_id"]
        assert signal["title"] == item["title"] and signal["summary"] == item["summary"]
        assert signal["category"] == SAVE["category"] and item["link"] in signal["source"]
        assert overview["ideas"] == []
        assert c.get(PROJECT + "/calendar").json()["drafts"] == []
        assert c.get(PROJECT + "/dashboard").json()["operations"]["costs"] == []
        brief = {
            "audience": "新生",
            "channel": "小红书",
            "kind": "短帖",
            "signal_ids": [signal["id"]],
        }
        assert c.post(DESK + "/template", json=brief).status_code == 201
        assert c.post(path + "/delete", json=VERSION | {"confirmed": True}).is_success
        empty = c.get(FEEDS + "?state=saved").json()
        assert empty["feeds"] == [] and empty["items"] == [] and empty["total"] == 0
        after = c.get(DESK).json()
        assert after["signals"] == [signal] and len(after["ideas"]) == 3
        assert all(idea["signal_ids"] == [signal["id"]] for idea in after["ideas"])


def test_project_boundaries_apply_to_both_writes_and_deduplication(client, download):
    product(client, "甲")
    product(client, "乙")
    path = create(client)
    collect(client, path)
    other = path.replace(FEEDS, OTHER)
    assert client.get(OTHER).json()["feeds"] == []
    assert client.get(OTHER).json()["items"] == []
    assert client.post(other + "/sync", json=VERSION).status_code == 404
    assert client.post(other + "/delete", json=VERSION | {"confirmed": True}).status_code == 404
    item = client.get(FEEDS).json()["items"][0]
    assert client.post(f"{OTHER}/items/{item['id']}/state", json=SAVE).status_code == 404
    download.assert_called_once()
    second = create(client, OTHER)
    collect(client, second)
    (copy,) = client.get(OTHER).json()["items"]
    assert copy["id"] != item["id"] and copy["link"] == item["link"]
    assert client.post(f"{OTHER}/items/{copy['id']}/state", json=SAVE).is_success
    assert client.get(FEEDS).json()["total"] == 1
    assert client.get(DESK).json()["signals"] == []


def test_feed_cap_is_per_project_and_deletion_releases_a_slot(client, download):
    product(client, "甲")
    product(client, "乙")
    for i in range(20):
        entry = SOURCE | {"name": f"更新 {i}", "url": f"{LINK}feed-{i}"}
        assert client.post(FEEDS, json=entry).status_code == 201
    assert client.post(FEEDS, json=SOURCE).status_code in (409, 422, 429)
    create(client, OTHER)
    feeds = client.get(FEEDS).json()["feeds"]
    assert len(feeds) == 20
    old = f"{FEEDS}/{max(f['id'] for f in feeds)}"
    assert client.post(old + "/delete", json=VERSION | {"confirmed": True}).is_success
    create(client)
    assert len(client.get(FEEDS).json()["feeds"]) == 20
    download.assert_not_called()


def test_deduplicate_within_batch_by_guid_and_across_feeds_by_link(client, download):
    product(client)
    first = create(client)
    second = create(client, name="校报", url="https://campus.example.org/news")
    download.side_effect = [
        rss(article(1), article(1)),
        rss(article(2, guid="post-1")),
        rss(article(1, guid="reprint"), article(3, guid="post-1")),
    ]
    collect(client, first)
    collect(client, first)
    collect(client, second)
    data = client.get(FEEDS).json()
    assert {item["link"] for item in data["items"]} == {LINK + "1", LINK + "3"}
    assert data["total"] == 2
    assert sorted((f["added"], f["skipped"]) for f in data["feeds"]) == [(0, 1), (1, 1)]
    filtered = client.get(FEEDS, params={"feed_id": second.rsplit("/", 1)[1]}).json()
    assert filtered["counts"]["pending"] == 1 and filtered["total"] == 1
    assert filtered["items"][0]["link"] == LINK + "3"


def test_conditionals_and_fetch_failure_preserve_the_inbox(client, download):
    product(client)
    path = create(client)
    etag = '"version-1"'
    download.side_effect = [
        rss(article(), etag=etag, modified=DATE),
        Downloaded(None, etag, DATE),
        FeedError("订阅源连接超时。"),
        rss(article(), article(2)),
    ]
    collect(client, path)
    download.assert_called_with(SOURCE["url"], None, None)
    collect(client, path)
    download.assert_called_with(SOURCE["url"], etag, DATE)
    data = client.get(FEEDS).json()
    (feed,) = data["feeds"]
    assert feed["added"] == 0 and feed["last_success_at"] and not feed["last_error"]
    assert client.post(path + "/sync", json=VERSION).status_code == 502
    download.assert_called_with(SOURCE["url"], etag, DATE)
    failed = client.get(FEEDS).json()
    assert failed["items"] == data["items"]
    (error,) = failed["feeds"]
    assert error["last_error"] and not error["fetching"]
    assert error["last_success_at"] == feed["last_success_at"]
    collect(client, path)
    recovered = client.get(FEEDS).json()
    assert recovered["total"] == 2 and recovered["feeds"][0]["last_error"] is None


def test_overlapping_requests_do_not_fetch_twice_or_block_other_writes(client, download):
    product(client)
    path = create(client)
    entered, finish = Event(), Event()

    def slow(*args, **kwargs):
        entered.set()
        assert finish.wait(10)
        return rss(article())

    download.side_effect = slow
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(collect, client, path)
        try:
            assert entered.wait(5)
            assert client.get(FEEDS).json()["feeds"][0]["fetching"]
            assert client.post(path + "/sync", json=VERSION).status_code == 409
            product(client, "其他项目")
        finally:
            finish.set()
        request.result()
    download.assert_called_once()
    assert client.get(FEEDS).json()["total"] == 1


def test_inbox_pagination_and_invalid_filters(client, download):
    product(client)
    path = create(client)
    download.return_value = rss(*(article(i) for i in range(23)))
    collect(client, path)
    first = client.get(FEEDS).json()
    last = client.get(FEEDS + "?offset=20").json()
    assert first["total"] == last["total"] == 23
    assert len(first["items"]) == 20 and len(last["items"]) == 3
    assert len({item["id"] for item in first["items"] + last["items"]}) == 23
    for invalid in ("offset=-1", "state=unknown", "feed_id=0"):
        assert client.get(FEEDS + "?" + invalid).status_code == 422


def test_long_article_url_kept_after_removal_and_old_ids_never_reused(client, download):
    product(client)
    path = create(client)
    link = LINK + "a" * 310
    download.return_value = rss(f"<item><title>原文</title><link>{link}</link></item>")
    collect(client, path)
    old = client.get(FEEDS).json()["items"][0]["id"]
    action = f"{FEEDS}/items/{old}/state"
    assert client.post(action, json=SAVE).is_success
    assert client.post(path + "/delete", json=VERSION | {"confirmed": True}).is_success
    (signal,) = client.get(DESK).json()["signals"]
    assert signal["source"].endswith(link)
    second = create(client)
    assert second != path
    collect(client, second)
    assert client.post(action, json=SAVE).status_code == 404
    item = client.get(FEEDS).json()["items"][0]
    assert client.post(f"{FEEDS}/items/{item['id']}/state", json=SAVE).is_success
    assert client.get(DESK).json()["signals"] == [signal]
