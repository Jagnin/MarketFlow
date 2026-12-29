"""Dashboard counts come only from the selected product's local ledger."""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dashboard.operations import operations
from app.db import connect, migrate
from app.jobs.models import Job
from app.library.demo import seed_examples
from app.library.models import Document, Version
from app.planning.models import PlanCharge
from app.review.models import ReviewEvent, Revision
from app.review.service import append_revision
from app.writing.models import DraftRun
from app.writing.service import save_initial

START, END = date(2026, 1, 31), date(2026, 2, 2)
FIRST = "2026-01-31T00:00:00+08:00"
LAST = "2026-02-02T23:59:59.999999+08:00"
BEFORE = "2026-01-30T23:59:59.999999+08:00"
AFTER = "2026-02-03T00:00:00+08:00"


@pytest.fixture
def db(tmp_path):
    engine = connect(tmp_path)
    try:
        migrate(engine)
        seed_examples(engine)
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def run(db, at, *, product=1, model="mock", cost=0, tokens=None, state="draft"):
    version = db.scalar(
        select(Version.id).join(Document).where(Document.product_id == product).limit(1)
    )
    row = DraftRun(
        version_id=version,
        created_at=at,
        model=model,
        state=state,
        brief={"channel": "小红书", "kind": "短帖", "audience": "学生", "excerpts": []},
        cost_micro=cost,
        input_tokens=tokens,
    )
    db.add(row)
    db.flush()
    if state == "draft":
        save_initial(db, row, "虚构内容")
        return db.scalar(select(Revision).where(Revision.run_id == row.id))


def decide(db, revision, *actions):
    for action in actions:
        db.add(ReviewEvent(revision_id=revision.id, action=action, created_at=LAST, reason="测试"))


def test_each_run_only_counts_once_and_latest_review_includes_older_manuscripts(db):
    decide(db, run(db, BEFORE), "submit")
    changed = run(db, FIRST)
    decide(db, changed, "submit", "approve")
    append_revision(db, changed, title="改写")
    decide(db, run(db, FIRST), "submit", "return")
    decide(db, run(db, LAST), "submit", "return", "submit", "approve")
    decide(db, run(db, LAST, product=2), "submit")
    run(db, FIRST, state="failed")
    run(db, LAST, state="pending")
    db.commit()

    report = operations(db, 1, START, END)
    assert [(d.day, d.drafts) for d in report.production] == [
        ("2026-01-31", 2),
        ("2026-02-01", 0),
        ("2026-02-02", 1),
    ]
    assert report.review.model_dump() == {"draft": 2, "pending": 1, "approved": 1, "returned": 1}
    assert report.costs == []


def test_receipts_and_holds_span_months_and_remain_separate_from_draft_counts(db):
    first = run(db, FIRST, model="fixture", cost=25, tokens=12)
    run(db, FIRST, model="fixture", cost=70, tokens=15, state="failed")
    run(db, LAST, model="fixture", cost=300, state="failed")
    run(db, BEFORE, model="fixture", cost=600)
    run(db, AFTER, model="fixture", cost=700, tokens=7)
    other = run(db, FIRST, product=2, model="fixture", cost=800)
    for revision, at, amount, tokens in [
        (first, BEFORE, 600, 8),
        (first, FIRST, 100, None),
        (first, LAST, 11, 0),
        (first, AFTER, 700, None),
        (other, FIRST, 800, 10),
    ]:
        db.add(
            PlanCharge(
                revision_id=revision.id,
                model="fixture",
                created_at=at,
                cost_micro=amount,
                input_tokens=tokens,
            )
        )
    db.commit()

    report = operations(db, 1, START, END)
    assert [d.drafts for d in report.production] == [1, 0, 0]
    assert [c.model_dump() for c in report.costs] == [
        {"kind": "writing", "estimated_micro": 95, "held_micro": 300},
        {"kind": "plan", "estimated_micro": 11, "held_micro": 100},
    ]


def test_zero_cost_receipt_is_distinct_from_no_calls(db):
    run(db, FIRST, model="local:fixture", tokens=20)
    run(db, LAST, model="fixture", state="skipped")
    db.commit()

    (cost,) = operations(db, 1, START, START).costs
    assert cost.model_dump() == {"kind": "writing", "estimated_micro": 0, "held_micro": 0}
    assert operations(db, 1, END, END).costs == []


def test_active_jobs_cross_periods_but_finished_jobs_use_beijing_creation_date(db):
    before = "2026-01-30T15:59:59.999999+00:00"
    first = "2026-01-30T16:00:00+00:00"
    last = "2026-02-02T15:59:59.999999+00:00"
    after = "2026-02-02T16:00:00+00:00"
    for product, at, status in [
        (1, before, "queued"),
        (1, before, "running"),
        (1, before, "cancelling"),
        (1, before, "failed"),
        (1, first, "succeeded"),
        (1, last, "partial"),
        (1, after, "interrupted"),
        (2, first, "cancelled"),
        (2, first, "running"),
    ]:
        db.add(
            Job(
                product_id=product,
                request_key=str(uuid4()),
                fingerprint="test",
                kind="template",
                total=1,
                created_at=at,
                status=status,
                message="",
                events=[],
            )
        )
    db.commit()

    report = operations(db, 1, START, END)
    assert report.jobs.model_dump() == {
        "queued": 1,
        "running": 1,
        "cancelling": 1,
        "succeeded": 1,
        "partial": 1,
        "failed": 0,
        "interrupted": 0,
        "cancelled": 0,
    }
