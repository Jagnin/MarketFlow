"""Campaign changes are atomic with the resulting desk snapshot."""

from fastapi import HTTPException
from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from app.intelligence.models import Signal
from app.library.service import check_product, name_key
from app.writing.service import timestamp

from .models import Campaign, CampaignSignal, Expense
from .read import desk
from .schemas import Archive, Brief, Change, Charge, Confirm, Desk, Edit, Version


def current(db: Session, product_id: int, campaign_id: int, body: Version) -> Campaign:
    """Check the version and lifecycle under an existing write lock."""
    row = db.get(Campaign, campaign_id)
    if not row or row.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这场活动。")
    if row.version != body.version:
        raise HTTPException(409, "活动已在其他窗口更新，请刷新后核对。")
    if row.archived and not isinstance(body, Archive):
        raise HTTPException(409, "活动已归档，请先恢复。")
    if row.state == "completed" and not isinstance(body, (Archive, Change)):
        raise HTTPException(409, "活动已完成，请先重新开启。")
    return row


def saved(db: Session, row: Campaign, *, new: bool = False) -> Desk:
    if not new:
        row.version += 1
    row.updated_at = timestamp()
    db.flush()
    result = desk(db, row.product_id)
    db.commit()
    return result


def _brief(db: Session, row: Campaign, body: Brief) -> None:
    key = name_key(body.name)
    if db.scalar(
        select(Campaign.id).where(
            Campaign.product_id == row.product_id, Campaign.name_key == key, Campaign.id != row.id
        )
    ):
        raise HTTPException(409, "项目中已有同名活动，请核对归档或更换名称。")
    previous = (
        set(db.scalars(select(CampaignSignal.signal_id).filter_by(campaign_id=row.id)))
        if row.id
        else set()
    )
    if body.signal_ids:
        signals = list(
            db.scalars(
                select(Signal).where(
                    Signal.product_id == row.product_id, Signal.id.in_(body.signal_ids)
                )
            )
        )
        if len(signals) != len(body.signal_ids):
            raise HTTPException(404, "当前项目中找不到选中的情报。")
        if any(s.archived and s.id not in previous for s in signals):
            raise HTTPException(409, "新选的情报已归档，请先恢复。")
    if row.id and db.scalar(
        select(Expense.id).where(
            Expense.campaign_id == row.id,
            Expense.voided.is_(False),
            or_(Expense.spent_on < body.start_on, Expense.spent_on > body.end_on),
        )
    ):
        raise HTTPException(409, "新周期未涵盖已登记支出，请核对日期。")
    for field in Brief.model_fields:
        if field != "signal_ids":
            setattr(row, field, getattr(body, field))
    row.name_key = key
    db.add(row)
    db.flush()
    if previous:
        db.execute(delete(CampaignSignal).where(CampaignSignal.campaign_id == row.id))
    db.add_all(
        CampaignSignal(campaign_id=row.id, signal_id=sid, position=position)
        for position, sid in enumerate(body.signal_ids)
    )


def create(db: Session, product_id: int, body: Brief) -> Desk:
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    now = timestamp()
    row = Campaign(product_id=product_id, created_at=now, updated_at=now)
    _brief(db, row, body)
    return saved(db, row, new=True)


def change(db: Session, product_id: int, campaign_id: int, body: Edit | Archive | Change) -> Desk:
    db.execute(text("BEGIN IMMEDIATE"))
    row = current(db, product_id, campaign_id, body)
    if isinstance(body, Edit):
        _brief(db, row, body)
    elif isinstance(body, Archive):
        if row.archived == body.archived:
            raise HTTPException(409, "归档状态未变化，请刷新后核对。")
        row.archived = body.archived
    else:
        if row.state == body.state:
            raise HTTPException(409, "活动状态未变化，请刷新后核对。")
        row.state = body.state
    return saved(db, row)


def spend(db: Session, product_id: int, campaign_id: int, body: Charge) -> Desk:
    db.execute(text("BEGIN IMMEDIATE"))
    row = current(db, product_id, campaign_id, body)
    now = timestamp()
    if not row.start_on <= body.spent_on <= min(now[:10], row.end_on):
        raise HTTPException(422, "支出日期需在活动周期内，且不晚于今天（北京时间）。")
    db.add(Expense(campaign_id=row.id, created_at=now, **body.model_dump(exclude={"version"})))
    return saved(db, row)


def void(db: Session, product_id: int, campaign_id: int, expense_id: int, body: Confirm) -> Desk:
    db.execute(text("BEGIN IMMEDIATE"))
    row = current(db, product_id, campaign_id, body)
    expense = db.get(Expense, expense_id)
    if not expense or expense.campaign_id != row.id:
        raise HTTPException(404, "当前活动中找不到这笔支出。")
    if expense.voided:
        raise HTTPException(409, "这笔支出已作废。")
    expense.voided = True
    expense.voided_at = timestamp()
    return saved(db, row)
