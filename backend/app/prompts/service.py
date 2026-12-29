"""Immutable instruction history and independent, revision-checked active pointers."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import get_args

from fastapi import HTTPException
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.library.service import check_product
from app.writing.schemas import Channel

from .models import PromptSlot, PromptVersion
from .schemas import Save, Scope, Slot, Switch, Version

POSITIONS = (
    ("writing", None),
    *(("platform", channel) for channel in get_args(Channel)),
    ("planning", None),
)


@dataclass(frozen=True)
class Active:
    number: int
    revision: int
    content: str


def current(db: Session, product_id: int, scope: Scope, channel: Channel | None = None) -> Active:
    """Read exactly the active text inside the caller's snapshot, including a reset."""
    row = db.execute(
        select(PromptSlot.active, PromptSlot.revision, PromptVersion.content)
        .select_from(PromptSlot)
        .outerjoin(
            PromptVersion,
            and_(
                PromptVersion.product_id == PromptSlot.product_id,
                PromptVersion.scope == PromptSlot.scope,
                PromptVersion.channel == PromptSlot.channel,
                PromptVersion.number == PromptSlot.active,
            ),
        )
        .where(
            PromptSlot.product_id == product_id,
            PromptSlot.scope == scope,
            PromptSlot.channel == (channel or ""),
        )
    ).one_or_none()
    if row is None:
        return Active(0, 0, "")
    if row.active and row.content is None:
        raise HTTPException(409, "找不到已启用的提示词版本，请检查提示词中心。")
    return Active(row.active, row.revision, row.content or "")


def overview(db: Session, product_id: int) -> list[Slot]:
    """Represent untouched slots without inserting defaults or querying each slot."""
    db.execute(text("BEGIN"))
    check_product(db, product_id)
    slots = {
        (scope, channel or ""): Slot(
            scope=scope, channel=channel, revision=0, active=0, versions=[]
        )
        for scope, channel in POSITIONS
    }
    for row in db.scalars(select(PromptSlot).where(PromptSlot.product_id == product_id)):
        slot = slots[row.scope, row.channel]
        slot.active, slot.revision = row.active, row.revision
    for version in db.scalars(
        select(PromptVersion)
        .where(PromptVersion.product_id == product_id)
        .order_by(PromptVersion.number.desc())
    ):
        slots[version.scope, version.channel].versions.append(Version.model_validate(version))
    return list(slots.values())


def update(db: Session, product_id: int, body: Save | Switch) -> Slot:
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    channel = body.channel or ""
    row = db.get(PromptSlot, (product_id, body.scope, channel))
    revision = row.revision if row else 0
    if revision != body.revision:
        raise HTTPException(409, "提示词已变化，请刷新并核对当前版本。")
    versions = [
        Version.model_validate(saved)
        for saved in db.scalars(
            select(PromptVersion)
            .where(
                PromptVersion.product_id == product_id,
                PromptVersion.scope == body.scope,
                PromptVersion.channel == channel,
            )
            .order_by(PromptVersion.number.desc())
        )
    ]
    if isinstance(body, Save):
        number = versions[0].number + 1 if versions else 1
        if row is None:
            row = PromptSlot(
                product_id=product_id, scope=body.scope, channel=channel, active=0, revision=0
            )
            db.add(row)
            db.flush()
        version = Version(
            number=number,
            name=body.name,
            content=body.content,
            created_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        )
        db.add(
            PromptVersion(
                product_id=product_id, scope=body.scope, channel=channel, **version.model_dump()
            )
        )
        versions.insert(0, version)
    else:
        number = body.number
        if number and not any(v.number == number for v in versions):
            raise HTTPException(404, "当前产品和用途下找不到该提示词版本。")

    # Going back to an older number still invalidates confirmations made before the switch.
    if row and row.active != number:
        row.active = number
        revision += 1
        row.revision = revision
    result = Slot(
        scope=body.scope, channel=body.channel, revision=revision, active=number, versions=versions
    )
    db.commit()
    return result
