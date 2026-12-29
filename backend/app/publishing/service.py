"""Read the queue from approvals; never copy manuscript text or image bytes into a post."""

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased, selectinload

from app.accounts.models import Account
from app.accounts.service import get_account
from app.library.models import Document, Version
from app.library.service import check_product
from app.review.models import ReviewEvent, Revision
from app.review.service import lock_current
from app.writing.models import DraftRun
from app.writing.service import timestamp

from .models import Simulation
from .schemas import Item, ManualRecord, NewRecord, Overview, RecordVersion, UpdateMetrics
from .xhs import require_materials


def _latest_revision():
    other = aliased(Revision)
    return (
        select(func.max(other.number))
        .where(other.run_id == Revision.run_id)
        .correlate(Revision)
        .scalar_subquery()
    )


def overview(db: Session, product_id: int) -> Overview:
    check_product(db, product_id)
    destinations = db.scalars(
        select(Account)
        .where(Account.product_id == product_id, Account.archived.is_(False))
        .order_by(Account.id)
    )
    result = Overview(accounts=list(destinations))
    # Only the last attempt can be active. An undone attempt supplies a retry token.
    attempt = (
        select(func.max(Simulation.id))
        .where(Simulation.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    decision = (
        select(func.max(ReviewEvent.id))
        .where(ReviewEvent.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    current = Revision.number == _latest_revision()
    query = (
        select(Revision, DraftRun.brief, ReviewEvent.id, Simulation, current)
        .select_from(Revision)
        .join(DraftRun, DraftRun.id == Revision.run_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .join(ReviewEvent, ReviewEvent.id == decision)
        .outerjoin(Simulation, Simulation.id == attempt)
        .options(selectinload(Revision.pages))
        .where(
            Document.product_id == product_id,
            DraftRun.state == "draft",
            ReviewEvent.action == "approve",
            current | (Simulation.id.is_not(None) & Simulation.undone_at.is_(None)),
        )
        .order_by(ReviewEvent.id.desc())
    )
    for revision, brief, event_id, last, is_current in db.execute(query):
        record = last if last and not last.undone_at else None
        item = Item(
            id=revision.run_id,
            revision=revision.number,
            event_id=event_id,
            previous_id=last.id if last and last.undone_at else None,
            title=revision.title,
            topic=brief["topic"],
            kind=revision.kind,
            channel=revision.channel,
            has_cover=revision.cover_id is not None,
            image_count=len(revision.image_ids),
            current=is_current,
            record=record,
        )
        (result.records if record else result.queue).append(item)
    result.records.sort(key=lambda item: item.record.id, reverse=True)
    return result


def record(db: Session, product_id: int, run_id: int, body: NewRecord) -> None:
    # Lock before validating BOTH the approved revision and account label shown to the user.
    _, revision, status = lock_current(db, product_id, run_id, body)
    if status != "approved":
        raise HTTPException(403, "请先在审核中心批准当前版本。")
    account = get_account(db, product_id, body.account_id)
    if account.archived or account.name != body.account_name:
        raise HTTPException(409, "账号已改名或归档，请刷新后重新选择。")
    if revision.channel != account.channel:
        raise HTTPException(409, "请为稿件指定目标平台并重新审核，或选择同平台的账号。")
    note_url = None
    if isinstance(body, ManualRecord):
        require_materials(revision)
        note_url = body.note_url
        if db.scalar(select(Simulation.id).where(Simulation.note_url == note_url)) is not None:
            raise HTTPException(409, "该笔记链接已登记，请先核对发布记录。")
    last = db.scalar(
        select(Simulation)
        .where(Simulation.revision_id == revision.id)
        .order_by(Simulation.id.desc())
        .limit(1)
    )
    if last and not last.undone_at:
        raise HTTPException(409, "该版本已有发布记录，请刷新后核对。")
    if (last.id if last else None) != body.previous_id:
        raise HTTPException(409, "队列已变化，请刷新后重新确认。")
    db.add(
        Simulation(
            revision_id=revision.id,
            event_id=body.event_id,
            account_id=account.id,
            account_name=account.name,
            created_at=timestamp(),
            note_url=note_url,
        )
    )


def _locked_record(db: Session, product_id: int, record_id: int, body: RecordVersion):
    db.execute(text("BEGIN IMMEDIATE"))
    row = db.execute(
        select(Simulation, Revision.number == _latest_revision())
        .select_from(Simulation)
        .join(Revision, Revision.id == Simulation.revision_id)
        .join(Version, Version.id == Revision.version_id)
        .join(Document)
        .join(Account, Account.id == Simulation.account_id)
        .where(
            Simulation.id == record_id,
            Document.product_id == product_id,
            Account.product_id == product_id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "当前项目中没有这条发布记录。")
    post, is_current = row
    if post.undone_at or post.version != body.version:
        raise HTTPException(409, "发布记录已变化，请刷新后再操作。")
    return post, is_current


def save_metrics(db: Session, product_id: int, record_id: int, body: UpdateMetrics) -> None:
    post, _ = _locked_record(db, product_id, record_id, body)
    post.metrics = body.metrics.model_dump()
    post.version += 1


def undo(db: Session, product_id: int, record_id: int, body: RecordVersion) -> None:
    post, is_current = _locked_record(db, product_id, record_id, body)
    if not is_current:
        raise HTTPException(409, "稿件已有新版本，旧版记录不能移回队列。")
    post.undone_at = timestamp()
    post.metrics = None
    post.note_url = None
    post.version += 1
