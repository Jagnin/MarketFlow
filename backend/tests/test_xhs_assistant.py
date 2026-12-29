"""Manual Xiaohongshu handoff tested entirely on disposable, local SQLite data."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
import test_covers as sample
import test_publishing as desk
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.publishing.models import Simulation

MANUAL = desk.PATH + "/1/manual"
BUNDLE = desk.PATH + "/1/bundle"
SIMULATE = desk.PATH + "/1/simulate"
UNDO = desk.PATH + "/records/1/undo"
TITLE = "松页校园日记 🌿"
BODY = "如何离线记笔记？\n\n#校园 #学习\n"
NOTE_ID = "abcdef0123456789abcdef01"
CANONICAL = "https://www.xiaohongshu.com/explore/" + NOTE_ID
SHARE = f"HTTPS://WWW.xiaohongshu.com/discovery/item/{NOTE_ID.upper()}/?xsec_token=private#ref"


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as client:
        assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        desk.add_account(client)
        yield client


def edit(client, title=TITLE, channel="小红书"):
    fields = dict(title=title, body=BODY, channel=channel, kind="短帖", audience="学生")
    assert client.post(sample.ONE + "/edit", json=sample.expected(client) | fields).is_success


def prepare(client, image=None):
    edit(client)
    assert sample.attach(client, image or sample.pixels(), sample.expected(client)).is_success
    return sample.approve(client)


def report(client):
    return desk.payload(client) | dict(note_url=SHARE, checked=True)


@pytest.mark.parametrize("fmt,ext", [("PNG", "png"), ("JPEG", "jpg"), ("WEBP", "webp")])
def test_approved_materials_only(client, fmt, ext):
    image = sample.pixels(fmt)
    approved = prepare(client, image)
    before = client.get(desk.PATH).json()
    response = client.post(BUNDLE, json=approved)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    assert "marketflow-xhs-1-v3.zip" in response.headers["content-disposition"]
    with ZipFile(BytesIO(response.content)) as archive:
        assert archive.namelist() == ["title.txt", "body.txt", "cover." + ext]
        assert archive.read("title.txt") == TITLE.encode()
        assert archive.read("body.txt") == BODY.encode()
        assert archive.read("cover." + ext) == image
    assert client.get(desk.PATH).json() == before
    assert client.post(BUNDLE, json=approved | {"title": "擅自修改"}).status_code == 422


def test_report_metrics_undo_and_retry(client, tmp_path):
    prepare(client)
    payload = report(client)
    response = client.post(MANUAL, json=payload)
    assert response.status_code == 201
    assert "private" not in response.text and "xsec_token" not in response.text
    result = response.json()
    assert not result["queue"]
    record = result["records"][0]["record"]
    assert record["note_url"] == CANONICAL and record["metrics"] is None
    assert client.post(SIMULATE, json=desk.payload(client)).status_code == 409
    stats = {"version": 1, "metrics": desk.STATS}
    updated = client.post(desk.PATH + "/records/1/metrics", json=stats).json()
    assert updated["records"][0]["record"]["metrics"] == desk.STATS
    with sample.local(tmp_path) as fresh:
        assert fresh.get(desk.PATH).json() == updated
    assert client.post(UNDO, json={"version": 1}).status_code == 409
    restored = client.post(UNDO, json={"version": 2}).json()
    assert not restored["records"] and restored["queue"][0]["previous_id"] == 1
    with client.app.state.engine.connect() as connection:
        columns = select(Simulation.note_url, Simulation.metrics)
        assert connection.execute(columns).one() == (None, None)
    assert client.post(MANUAL, json=payload).status_code == 409
    retry = payload | {"previous_id": 1, "note_url": CANONICAL}
    assert client.post(MANUAL, json=retry).status_code == 201


def test_only_explicit_reports_with_valid_links(client):
    prepare(client)
    data = report(client)
    assert client.post(SIMULATE, json=data).status_code == 422
    for name in ["checked", "note_url"]:
        missing = data.copy()
        missing.pop(name)
        assert client.post(MANUAL, json=missing).status_code == 422
    for value in [False, 1, "true", None]:
        assert client.post(MANUAL, json=data | {"checked": value}).status_code == 422
    for url in [
        "https://xhslink.com/abc",
        f"https://xiaohongshu.com/explore/{NOTE_ID}",
        f"https://www.xiaohongshu.com@fake.test/explore/{NOTE_ID}",
        f"https://www.xiaohongshu.com.fake.test/explore/{NOTE_ID}",
        f"https://www.xiaohongshu.com:443/explore/{NOTE_ID}",
        f"https://www.xiaohongshu.com/explore/../explore/{NOTE_ID}",
        f"https://www.xiaohongshu.com/explore/%2F{NOTE_ID}",
        CANONICAL.replace("https:", "http:"),
        CANONICAL[:-1],
        CANONICAL[:-1] + "g",
        CANONICAL + "0",
        CANONICAL + "//",
        CANONICAL + "\n",
        CANONICAL + "?xsec_token=private\nfake",
        "分享笔记 " + SHARE,
    ]:
        response = client.post(MANUAL, json=data | {"note_url": url})
        assert response.status_code == 422
        assert "长链接" in response.text and "private" not in response.text
    assert not client.get(desk.PATH).json()["records"]


@pytest.mark.parametrize("absent", ["title", "cover", "channel"])
def test_incomplete_or_other_platform_still_allows_simulation(client, absent):
    channel = "X" if absent == "channel" else "小红书"
    edit(client, title="" if absent == "title" else TITLE, channel=channel)
    if absent != "cover":
        assert sample.attach(client, sample.pixels(), sample.expected(client)).is_success
    approved = sample.approve(client)
    account = {}
    if channel == "X":
        other = desk.add_account(client, "另一个账号", channel)
        account = dict(account_id=other["id"], account_name=other["name"])
    assert client.post(MANUAL, json=report(client) | account).status_code == 409
    assert client.post(BUNDLE, json=approved).status_code == 409
    result = client.post(SIMULATE, json=desk.payload(client) | account).json()
    assert result["records"][0]["record"]["note_url"] is None


def test_history_and_normalized_link_cannot_be_overwritten(client):
    for path, payload in [(MANUAL, report(client)), (BUNDLE, sample.expected(client))]:
        assert client.post(path, json=payload).status_code == 403
    approved = prepare(client)
    data = report(client)
    for path, payload in [(MANUAL, data), (BUNDLE, approved)]:
        assert client.post(path.replace(desk.PATH, desk.OTHER), json=payload).status_code == 404
        assert client.post(path, json=payload | {"event_id": 0}).status_code == 409
    assert client.post(MANUAL, json=data | {"account_name": "已改名"}).status_code == 409
    assert client.post(MANUAL, json=data).status_code == 201
    edit(client, title="更新后的笔记")
    assert client.post(UNDO, json={"version": 1}).status_code == 409
    assert client.post(BUNDLE, json=approved).status_code == 409
    assert client.post(MANUAL, json=data).status_code == 409
    sample.approve(client)
    duplicate = report(client) | {"note_url": CANONICAL + "?utm_source=test"}
    assert client.post(MANUAL, json=duplicate).status_code == 409
    new_data = report(client) | {"note_url": CANONICAL[:-1] + "2"}
    records = client.post(MANUAL, json=new_data).json()["records"]
    assert records[0]["current"] and not records[1]["current"]
    assert records[1]["record"]["note_url"] == CANONICAL


def test_account_archived_before_report(client):
    prepare(client)
    archived = {"name": "松页校园号", "archived": True}
    assert client.post(sample.BASE + "/accounts/1/edit", json=archived).is_success
    assert client.post(MANUAL, json=report(client)).status_code == 409


def test_simulation_and_report_are_mutually_exclusive(client, tmp_path):
    prepare(client)
    with sample.local(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        data, simulated = report(client), desk.payload(peer)
        first = pool.submit(client.post, MANUAL, json=data)
        second = pool.submit(peer.post, SIMULATE, json=simulated)
        assert sorted([first.result().status_code, second.result().status_code]) == [201, 409]
    assert len(client.get(desk.PATH).json()["records"]) == 1


def test_migration_retains_simulations_and_protects_reports(client):
    prepare(client)
    previous = client.post(SIMULATE, json=desk.payload(client)).json()
    config = Config()
    scripts = Path(__file__).resolve().parents[1] / "migrations"
    config.set_main_option("script_location", str(scripts).replace("%", "%%"))
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0007_publishing")
        command.upgrade(config, "head")
    assert client.get(desk.PATH).json() == previous
    assert client.post(MANUAL, json=report(client)).status_code == 409
    assert client.post(UNDO, json={"version": 1}).is_success
    assert client.post(MANUAL, json=report(client) | {"previous_id": 1}).status_code == 201
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="手工登记"):
            command.downgrade(config, "0007_publishing")
