from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.library.service import check_product, name_key

from .models import Account, DailyEntry
from .schemas import AccountInfo, CreateAccount, EditAccount, Entry, Overview, SaveEntry

BEIJING = timezone(timedelta(hours=8))


def today() -> str:
    return datetime.now(BEIJING).date().isoformat()


def overview(db: Session, product_id: int) -> Overview:
    check_product(db, product_id)
    query = (
        select(Account, DailyEntry)
        .outerjoin(DailyEntry)
        .where(Account.product_id == product_id)
        .order_by(Account.archived, Account.id, DailyEntry.day.desc())
    )
    accounts: dict[int, AccountInfo] = {}
    for account, entry in db.execute(query):
        if account.id not in accounts:
            accounts[account.id] = AccountInfo(
                id=account.id,
                name=account.name,
                channel=account.channel,
                archived=account.archived,
                entries=[],
            )
        if entry is not None:
            accounts[account.id].entries.append(Entry.model_validate(entry))
    return Overview(today=today(), accounts=list(accounts.values()))


def get_account(db: Session, product_id: int, account_id: int) -> Account:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.product_id == product_id)
    )
    if account is None:
        raise HTTPException(404, "在当前产品中找不到这个账号。")
    return account


def assign_name(db: Session, account: Account, name: str) -> None:
    key = name_key(name)
    duplicate = db.scalar(
        select(Account.id).where(
            Account.product_id == account.product_id,
            Account.channel == account.channel,
            Account.name_key == key,
            Account.id != account.id,
        )
    )
    if duplicate is not None:
        raise HTTPException(409, "当前产品在该平台已有同名账号，请检查已归档账号或更换名称。")
    account.name = name
    account.name_key = key


def create(db: Session, product_id: int, body: CreateAccount) -> None:
    check_product(db, product_id)
    account = Account(product_id=product_id, channel=body.channel)
    assign_name(db, account, body.name)
    db.add(account)


def edit(db: Session, product_id: int, account_id: int, body: EditAccount) -> None:
    account = get_account(db, product_id, account_id)
    assign_name(db, account, body.name)
    account.archived = body.archived


def save_entry(db: Session, product_id: int, account_id: int, body: SaveEntry) -> None:
    account = get_account(db, product_id, account_id)
    if account.archived:
        raise HTTPException(409, "账号已归档，请先恢复账号再录入数据。")
    if body.day > today():
        raise HTTPException(422, "不能录入未来日期的数据，请按北京时间选择日期。")

    current = db.get(DailyEntry, (account.id, body.day))
    # The browser sends the exact entry it saw, or null if it saw a blank day.
    expected = Entry.model_validate(current) if current is not None else None
    if body.previous != expected:
        raise HTTPException(409, "该日期的数据已变化，请刷新后核对再保存。")
    if current is None:
        db.add(DailyEntry(account_id=account.id, **body.model_dump(exclude={"previous"})))
    else:
        current.followers = body.followers
        current.views = body.views
        current.likes = body.likes
        current.comments = body.comments
        current.shares = body.shares
