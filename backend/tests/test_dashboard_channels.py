"""Product, reporting-window and source boundaries for dashboard channel totals."""

from datetime import date

import pytest
import test_covers as sample
import test_publishing as desk
import test_xhs_assistant as xhs
from sqlalchemy.orm import Session

from app.accounts.models import DailyEntry
from app.dashboard.channels import channels
from app.publishing import service
from app.publishing.models import Simulation

START = date(2026, 1, 31)
END = date(2026, 2, 6)
FIRST = "2026-01-31T00:00:00+08:00"
LAST = "2026-02-06T23:59:59.999999+08:00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    with sample.local(tmp_path) as client:
        assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
        desk.add_account(client)
        monkeypatch.setattr(service, "timestamp", lambda: FIRST)
        yield client


def test_active_accounts_include_unreported_days_as_missing_not_zero(client):
    desk.add_account(client, "空白账号", "B站")
    desk.add_account(client, "归档账号")
    desk.add_account(client, base="/api/products/2")
    rename = {"name": "归档账号", "archived": True}
    assert client.post(sample.BASE + "/accounts/3/edit", json=rename).is_success
    with Session(client.app.state.engine) as db:
        for account_id in [1, 2, 3, 4]:
            for day in ["2026-02-07", "2026-02-06", "2026-01-31", "2026-01-30"]:
                if account_id == 2 and day != "2026-01-30":
                    continue
                db.add(
                    DailyEntry(
                        account_id=account_id,
                        day=day,
                        followers=42,
                        views=0,
                        likes=0,
                        comments=0,
                        shares=0,
                    )
                )
        db.flush()
        result = channels(db, 1, START, END)
        assert [a.id for a in result.accounts] == [1, 2]
        assert result.accounts[0].channel == "小红书"
        assert [entry.day for entry in result.accounts[0].entries] == ["2026-01-31", "2026-02-06"]
        assert result.accounts[0].entries[0].views == 0
        assert result.accounts[1].entries == []
        assert not result.publications
        assert [a.id for a in channels(db, 2, START, END).accounts] == [4]


def test_publications_keep_old_versions_and_archived_accounts_separate_from_day_counts(client):
    xhs.prepare(client)
    assert client.post(xhs.MANUAL, json=xhs.report(client)).is_success
    stats = {"version": 1, "metrics": desk.STATS | {"views": None, "likes": 0}}
    assert client.post(desk.PATH + "/records/1/metrics", json=stats).is_success
    # Publishing a newer revision must not remove the older post from the period.
    xhs.edit(client, title="补充版")
    desk.start(client)
    with Session(client.app.state.engine) as db:
        result = channels(db, 1, START, END)
        assert not result.accounts[0].entries
        assert xhs.CANONICAL not in result.model_dump_json()
        assert xhs.TITLE not in result.model_dump_json()
    rename = {"name": "已归档", "archived": True}
    assert client.post(sample.BASE + "/accounts/1/edit", json=rename).is_success
    with Session(client.app.state.engine) as db:
        archived = channels(db, 1, START, END)
        assert archived.accounts == []
        assert archived.publications == result.publications
        by_kind = {post.kind: post for post in result.publications}
        assert by_kind["manual"].model_dump() == {
            "channel": "小红书",
            "kind": "manual",
            "posts": 1,
            "measured": 1,
            "view_posts": 0,
            "views": None,
            "likes": "0",
            "comments": "17",
            "saves": None,
        }
        simulated = by_kind["simulation"]
        assert simulated.posts == 1 and simulated.measured == 0
        assert simulated.views is None and simulated.likes is None


def test_publication_window_undo_and_exact_large_counts(client, monkeypatch):
    for index, when in enumerate(
        [
            "2026-01-30T23:59:59.999999+08:00",
            FIRST,
            LAST,
            "2026-02-07T00:00:00+08:00",
            FIRST,
        ],
        start=1,
    ):
        monkeypatch.setattr(service, "timestamp", lambda value=when: value)
        xhs.edit(client, title=f"第 {index} 版")
        desk.start(client)
        stats = {"version": 1, "metrics": desk.STATS | {"views": 2**53 - 1}}
        assert client.post(desk.PATH + f"/records/{index}/metrics", json=stats).is_success
    assert client.post(desk.PATH + "/records/5/undo", json={"version": 2}).is_success
    with Session(client.app.state.engine) as db:
        (posts,) = channels(db, 1, START, END).publications
        assert posts.posts == posts.measured == posts.view_posts == 2
        assert posts.views == str(2 * (2**53 - 1))
        assert posts.comments == "34" and posts.likes == "0" and posts.saves is None


def test_both_revision_and_destination_must_belong_to_the_product(client):
    desk.start(client)
    other = desk.add_account(client, base="/api/products/2")
    with Session(client.app.state.engine) as db:
        assert not channels(db, 2, START, END).publications
        db.get(Simulation, 1).account_id = other["id"]
        db.flush()
        assert not channels(db, 1, START, END).publications
        assert not channels(db, 2, START, END).publications


def test_post_coverage_counts_explicit_zero_and_groups_by_channel(client):
    desk.start(client)
    other = desk.add_account(client, "校园视频", "B站")
    xhs.edit(client, title="校园采访", channel="B站")
    data = sample.approve(client) | {
        "account_id": other["id"],
        "account_name": other["name"],
        "previous_id": None,
    }
    assert client.post(xhs.SIMULATE, json=data).is_success
    stats = {"version": 1, "metrics": desk.STATS | {"views": 0}}
    assert client.post(desk.PATH + "/records/2/metrics", json=stats).is_success
    with Session(client.app.state.engine) as db:
        groups = {p.channel: p for p in channels(db, 1, START, END).publications}
        assert groups["小红书"].views is None
        assert groups["小红书"].view_posts == 0
        assert groups["B站"].views == "0"
        assert groups["B站"].view_posts == groups["B站"].measured == 1
