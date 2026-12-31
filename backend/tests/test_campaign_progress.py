"""Campaigns follow existing local plans, exact revisions and explicit publication reports."""

import test_calendar as calendar
import test_covers as sample
import test_gallery as gallery
import test_publishing as desk
import test_xhs_assistant as xhs
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from test_publishing import client as client

from app.campaigns.models import Campaign, PlanLink, RecordLink
from app.campaigns.progress import progress
from app.publishing import service as publishing
from app.publishing.models import Simulation

PATH = sample.BASE + "/campaigns"
CAMPAIGN = dict(
    name="春季读书会",
    goal="分享离线阅读经验",
    audience="学生",
    channels=["小红书", "B站", "抖音"],
    start_on="2024-02-28",
    end_on="2024-03-01",
    budget_fen=0,
    target_posts=3,
    target_views=None,
    signal_ids=[],
)
EMPTY = dict(views=None, likes=None, comments=None, saves=None, view_samples=0)


def read(client):
    response = client.get(PATH)
    assert response.is_success, response.text
    [campaign] = response.json()["campaigns"]
    return campaign["progress"]


def link(client, version, **target):
    response = client.post(PATH + "/1/link", json=dict(version=version, **target))
    assert response.is_success, response.text


def setup_slot(client, plan):
    created = client.post(PATH, json=CAMPAIGN)
    assert created.is_success, created.text
    assert client.post(calendar.PATH, json=plan).is_success
    link(client, 1, plan_id=1, plan_version=1)


def save_metrics(client, record, metrics):
    path = f"{desk.PATH}/records/{record}/metrics"
    response = client.post(path, json={"version": 1, "metrics": metrics})
    assert response.is_success, response.text


def test_plan_follows_topic_edits_review_and_exact_revision(client):
    setup_slot(client, calendar.PLAN)
    [item] = read(client)["items"]
    assert item["status"] == "topic" and not item["outside"]
    moved = calendar.PLAN | {"version": 1, "target": calendar.IDEA | {"channel": "X"}}
    assert client.put(calendar.FIRST, json=moved).is_success
    data = read(client)
    [item] = data["items"]
    assert item["outside"] and item["channel"] == "X"
    counts = {row["channel"]: row["planned"] for row in data["platforms"]}
    assert counts == {"小红书": 0, "B站": 0, "抖音": 0, "X": 1}
    linked = calendar.LINKED | {"version": 2, "planned_at": "2024-03-02T09:00"}
    assert client.put(calendar.FIRST, json=linked).is_success
    [draft] = read(client)["items"]
    assert draft["outside"] and draft["status"] == "draft" and draft["version"] == 3
    for action, status in [("submit", "pending"), ("approve", "approved")]:
        assert gallery.change(client, gallery.DECISION, action=action).is_success
        assert read(client)["items"][0]["status"] == status
    xhs.edit(client, title="新稿标题")
    assert client.post(calendar.PATH, json=calendar.linked(client)).is_success
    link(client, 2, plan_id=2, plan_version=1)
    current, old = read(client)["items"]
    assert (current["revision"], current["status"], current["topic"]) == (2, "draft", "新稿标题")
    assert (old["revision"], old["status"], old["topic"]) == (1, "outdated", draft["topic"])
    assert client.post(calendar.FIRST + "/cancel", json=calendar.CANCEL | {"version": 3}).is_success
    assert read(client)["items"] == [current]


def test_manual_report_undo_and_replacement_simulation(client, monkeypatch):
    xhs.edit(client)
    assert gallery.batch(client, gallery.RED, gallery.BLUE, gallery.GOLD).is_success
    gallery.approve(client, [1, 2, 3])
    setup_slot(client, calendar.linked(client))
    monkeypatch.setattr(publishing, "timestamp", lambda: "2024-03-01T16:05:04+00:00")
    assert client.post(xhs.MANUAL, json=xhs.report(client)).is_success
    data = read(client)
    [item] = data["items"]
    assert item["published_at"] == "2024-03-02T00:05" and item["outside"]
    assert not item["overdue"] and data["overdue"] == 0 and data["images"] == 3
    assert data["manual"] == 1 and data["simulated"] == 0 and data["totals"] == EMPTY
    save_metrics(client, 1, desk.STATS | {"views": None})
    assert read(client)["totals"] == EMPTY | {"likes": "0", "comments": "17"}
    assert client.post(xhs.UNDO, json={"version": 2}).is_success
    data = read(client)
    [restored] = data["items"]
    assert restored["status"] == "approved" and restored["record_id"] is None
    assert data["overdue"] == 1 and data["manual"] == 0 and data["totals"] == EMPTY
    assert client.post(xhs.SIMULATE, json=desk.payload(client) | {"previous_id": 1}).is_success
    save_metrics(client, 2, desk.STATS)
    xhs.edit(client, title="不同版本")
    data = read(client)
    [historical] = data["items"]
    assert historical["status"] == "simulated" and historical["record_id"] == 2
    assert historical["topic"] == xhs.TITLE and historical["images"] == 3
    assert data["manual"] == 0 and data["simulated"] == 1 and data["totals"] == EMPTY
    assert data["overdue"] == 0


def test_direct_record_is_not_a_plan_and_totals_preserve_missing_zero_and_large_counts(
    client, monkeypatch
):
    monkeypatch.setattr(publishing, "timestamp", lambda: "2024-03-01T23:59:59+08:00")
    xhs.prepare(client)
    setup_slot(client, calendar.linked(client))
    assert client.post(xhs.MANUAL, json=xhs.report(client)).is_success
    save_metrics(client, 1, desk.STATS | {"views": 2**53 - 1})
    xhs.edit(client, title="后续笔记")
    sample.approve(client)
    report = xhs.report(client) | {"note_url": xhs.CANONICAL.replace(xhs.NOTE_ID, "1" * 24)}
    assert client.post(xhs.MANUAL, json=report).is_success
    save_metrics(client, 2, desk.STATS | {"views": 2, "comments": None})
    assert read(client)["manual"] == 1
    link(client, 2, record_id=2)
    data = read(client)
    first, second = data["items"]
    assert not first["outside"] and not second["outside"]
    assert first["status"] == second["status"] == "manual"
    assert second["plan_id"] is None and second["version"] is None and second["planned_at"] is None
    assert data["totals"] == dict(
        views=str(2**53 + 1), likes="0", saves=None, comments="17", view_samples=2
    )
    channels = {row["channel"]: row for row in data["platforms"]}
    assert channels["小红书"] == dict(
        channel="小红书", manual=2, simulated=0, planned=1, metrics=data["totals"]
    )
    assert channels["抖音"]["metrics"] == EMPTY
    assert client.post(desk.PATH + "/records/2/undo", json={"version": 2}).is_success
    assert client.post(xhs.MANUAL, json=report | {"previous_id": 2}).is_success
    assert read(client)["items"] == [first]


def test_minute_boundary_scoped_batch_uses_two_metadata_reads(client):
    setup_slot(client, calendar.LINKED)
    assert client.post(calendar.PATH, json=calendar.PLAN).is_success
    link(client, 2, plan_id=2, plan_version=1)
    assert client.post(PATH, json=CAMPAIGN | {"name": "另一场活动"}).is_success
    assert client.post("/api/products/2/campaigns", json=CAMPAIGN).is_success
    engine = client.app.state.engine
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    with Session(engine) as db:
        campaigns = list(db.scalars(select(Campaign)))
        event.listen(engine, "before_cursor_execute", capture)
        try:
            result = progress(db, 1, campaigns, calendar.PLAN["planned_at"])
        finally:
            event.remove(engine, "before_cursor_execute", capture)
        assert set(result) == {1, 2} and not result[2].items
        assert result[1].overdue == 0 and [i.plan_id for i in result[1].items] == [1, 2]
        assert progress(db, 1, campaigns, "2024-02-29T09:16")[1].overdue == 2
    assert len(statements) == 2 and all(sql.startswith("select") for sql in statements)
    assert all(
        field not in " ".join(statements)
        for field in (".body", ".excerpts", ".data", ".markdown", ".note ")
    )


def test_inconsistent_links_never_count_a_record_twice_or_cross_projects(client):
    xhs.prepare(client)
    setup_slot(client, calendar.linked(client))
    assert client.post(xhs.MANUAL, json=xhs.report(client)).is_success
    save_metrics(client, 1, desk.STATS | {"views": 0})
    assert client.post(calendar.OTHER, json=calendar.PLAN).is_success
    other = desk.add_account(client, base="/api/products/2")
    with Session(client.app.state.engine) as db:
        # Exercise defensive reads against inconsistent links without committing
        # them. Normal writes reject both a duplicate and a foreign slot.
        campaign = db.get(Campaign, 1)
        db.add(RecordLink(campaign_id=1, record_id=1))
        db.add(PlanLink(campaign_id=1, plan_id=2))
        data = progress(db, 1, [campaign], calendar.PLAN["planned_at"])[1]
        assert len(data.items) == data.manual == data.totals.view_samples == 1
        assert data.items[0].plan_id == 1 and data.totals.views == "0"
        db.get(Simulation, 1).account_id = other["id"]
        isolated = progress(db, 1, [campaign], calendar.PLAN["planned_at"])[1]
        assert isolated.manual == 0 and isolated.totals.views is None
        assert isolated.items[0].record_id is None and isolated.items[0].status == "approved"
