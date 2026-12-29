"""End-to-end HTTP boundaries for the offline publication workflow."""

from concurrent.futures import ThreadPoolExecutor

import pytest
import test_covers as sample

BASE = sample.BASE
PATH = BASE + "/publishing"
OTHER = "/api/products/2/publishing"
STATS = dict(views=800, likes=0, saves=None, comments=17)


def add_account(client, name="松页校园号", channel="小红书", base=BASE):
    response = client.post(base + "/accounts", json={"channel": channel, "name": name})
    assert response.status_code == 201
    return next(a for a in response.json()["accounts"] if a["name"] == name)


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as client:
        assert client.post(BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        add_account(client)
        yield client


def payload(client):
    return sample.expected(client) | dict(account_id=1, account_name="松页校园号", previous_id=None)


def start(client):
    sample.approve(client)
    data = payload(client)
    response = client.post(PATH + "/1/simulate", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_persistent_snapshot_and_counts(client, tmp_path):
    image = sample.pixels()
    assert sample.attach(client, image).status_code == 200
    result = start(client)
    assert not result["queue"]
    row = result["records"][0]
    assert row["revision"] == 2 and row["current"] and row["has_cover"]
    assert row["record"]["metrics"] is None
    assert row["record"]["created_at"].endswith("+08:00")
    rename = {"name": "已改名", "archived": True}
    assert client.post(BASE + "/accounts/1/edit", json=rename).status_code == 200
    current = sample.expected(client)
    assert client.post(sample.ONE + "/cover/remove", json=current).status_code == 200
    board = client.get(PATH).json()
    assert not board["queue"] and not board["accounts"]
    assert not board["records"][0]["current"]
    assert board["records"][0]["record"]["account_name"] == "松页校园号"
    assert client.get(sample.ONE + "/versions/2/cover").content == image
    assert client.post(PATH + "/records/1/undo", json={"version": 1}).status_code == 409
    sample.approve(client)
    data = client.post(PATH + "/records/1/metrics", json={"version": 1, "metrics": STATS}).json()
    assert data["queue"][0]["revision"] == 3
    assert data["records"][0]["revision"] == 2
    assert data["records"][0]["record"]["metrics"] == STATS
    assert client.get(BASE + "/accounts").json()["accounts"][0]["entries"] == []
    with sample.local(tmp_path) as fresh:
        assert fresh.get(PATH).json() == data


def test_status_platform_account_and_product_boundaries(client):
    assert client.get(PATH).json()["queue"] == []
    assert client.post(PATH + "/1/simulate", json=payload(client)).status_code == 403
    assert client.post(
        sample.ONE + "/decision", json=sample.START | {"action": "submit"}
    ).is_success
    pending = payload(client)
    assert client.get(PATH).json()["queue"] == []
    assert client.post(PATH + "/1/simulate", json=pending).status_code == 403
    assert client.post(
        sample.ONE + "/decision", json=sample.expected(client) | {"action": "approve"}
    ).is_success
    approved = payload(client)
    assert client.get(PATH).json()["queue"][0]["event_id"] == approved["event_id"]
    assert client.post(PATH + "/1/simulate", json=pending).status_code == 409
    assert client.post(OTHER + "/1/simulate", json=approved).status_code == 404
    for account, status in [
        (add_account(client, "其他", "X"), 409),
        (add_account(client, base="/api/products/2"), 404),
    ]:
        data = approved | dict(account_id=account["id"], account_name=account["name"])
        assert client.post(PATH + "/1/simulate", json=data).status_code == status
    for patch in [{"account_name": "旧名称"}, {"revision": 2}, {"previous_id": 23}]:
        assert client.post(PATH + "/1/simulate", json=approved | patch).status_code == 409
    for patch in [{"publish": True}, {"account_id": True}, {"account_id": -1}]:
        assert client.post(PATH + "/1/simulate", json=approved | patch).status_code == 422
    assert client.post(
        BASE + "/accounts/1/edit", json={"name": "松页校园号", "archived": True}
    ).is_success
    assert client.post(PATH + "/1/simulate", json=approved).status_code == 409
    assert not client.get(PATH).json()["records"]
    assert len(client.get(PATH).json()["accounts"]) == 1


def test_replay_and_concurrent_publish(client, tmp_path):
    sample.approve(client)
    data = payload(client)
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(c.post, PATH + "/1/simulate", json=data) for c in (client, peer)]
        assert sorted(f.result().status_code for f in futures) == [201, 409]
    assert len(client.get(PATH).json()["records"]) == 1
    undo = client.post(PATH + "/records/1/undo", json={"version": 1}).json()
    assert not undo["records"] and undo["queue"][0]["previous_id"] == 1
    assert client.post(PATH + "/1/simulate", json=data).status_code == 409
    again = client.post(PATH + "/1/simulate", json=data | {"previous_id": 1}).json()
    assert again["records"][0]["record"]["id"] == 2
    assert client.post(PATH + "/records/1/undo", json={"version": 1}).status_code == 409
    assert (
        client.post(PATH + "/records/1/metrics", json={"version": 1, "metrics": STATS}).status_code
        == 409
    )


def test_metric_validation_isolation_undo_and_optimistic_lock(client):
    start(client)
    stats = PATH + "/records/1/metrics"
    data = {"version": 1, "metrics": STATS}
    assert not client.get(OTHER).json()["records"]
    assert client.post(OTHER + "/records/1/metrics", json=data).status_code == 404
    assert client.post(OTHER + "/records/1/undo", json={"version": 1}).status_code == 404
    for invalid in [True, -1, 0.5, "4", 2**53]:
        assert (
            client.post(stats, json=data | {"metrics": STATS | {"likes": invalid}}).status_code
            == 422
        )
    assert client.post(stats, json=data | {"metrics": dict.fromkeys(STATS)}).status_code == 422
    assert client.post(stats, json=data).status_code == 200
    assert client.post(stats, json=data).status_code == 409
    assert client.post(PATH + "/records/1/undo", json={"version": 1}).status_code == 409
    updated = client.post(stats, json={"version": 2, "metrics": STATS | {"saves": 0}}).json()
    assert updated["records"][0]["record"]["metrics"]["saves"] == 0
    assert not client.post(PATH + "/records/1/undo", json={"version": 3}).json()["records"]
    assert client.get(sample.ONE).json()["card"]["status"] == "approved"


def test_stale_revision_and_generic_platform_rejected(client):
    sample.approve(client)
    old = payload(client)
    assert client.post(
        sample.ONE + "/edit",
        json=sample.expected(client)
        | dict(title="", body="内容变了", channel="通用", kind="短帖", audience="学生"),
    ).is_success
    assert not client.get(PATH).json()["queue"]
    assert client.post(PATH + "/1/simulate", json=old).status_code == 409
    sample.approve(client)
    assert client.post(PATH + "/1/simulate", json=payload(client)).status_code == 409


def test_metrics_competing_with_undo_only_one_can_commit(client, tmp_path):
    start(client)
    data = {"version": 1, "metrics": STATS}
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        saving = pool.submit(client.post, PATH + "/records/1/metrics", json=data)
        undoing = pool.submit(peer.post, PATH + "/records/1/undo", json={"version": 1})
        saved = saving.result().status_code
        assert sorted([saved, undoing.result().status_code]) == [200, 409]
    result = client.get(PATH).json()
    if saved == 200:
        assert not result["queue"] and result["records"][0]["record"]["metrics"] == STATS
    else:
        assert not result["records"] and result["queue"][0]["previous_id"] == 1
