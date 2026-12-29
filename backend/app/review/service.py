"""Every action checks the exact saved revision AND the last decision under a write lock."""

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.writing.models import DraftRun
from app.writing.service import source, timestamp

from .models import ReviewEvent, Revision, RevisionImage
from .read import STATES, get_run
from .schemas import MAX_IMAGES, Decision, Edit, Expected, Export, Status


def lock_current(
    db: Session, product_id: int, run_id: int, expected: Expected
) -> tuple[DraftRun, Revision, Status]:
    db.execute(text("BEGIN IMMEDIATE"))
    run = get_run(db, product_id, run_id)
    current = db.scalars(
        select(Revision).where(Revision.run_id == run.id).order_by(Revision.number.desc()).limit(1)
    ).one()
    event = db.scalar(
        select(ReviewEvent)
        .where(ReviewEvent.revision_id == current.id)
        .order_by(ReviewEvent.id.desc())
        .limit(1)
    )
    if expected.revision != current.number or expected.event_id != (event.id if event else 0):
        raise HTTPException(409, "稿件版本或审核状态已变化，请刷新后核对最新稿。")
    return run, current, STATES[event.action] if event else "draft"


def append_revision(
    db: Session, current: Revision, *, image_ids: list[int] | None = None, **changes
) -> Revision:
    """Carry forward every unchanged field, never the prior review decisions."""
    ids = current.image_ids if image_ids is None else image_ids
    if len(ids) > MAX_IMAGES:
        raise HTTPException(409, f"每篇小红书稿件最多保存 {MAX_IMAGES} 张配图。")
    if len(ids) > 1 and changes.get("channel", current.channel) != "小红书":
        raise HTTPException(409, "多图仅适用于小红书，请先移除多余配图再更换平台。")
    fields = {
        "title": current.title,
        "body": current.body,
        "channel": current.channel,
        "kind": current.kind,
        "audience": current.audience,
        "version_id": current.version_id,
        "excerpts": current.excerpts,
        "cover_id": ids[0] if ids else None,
        "pages": [
            RevisionImage(position=position, asset_id=asset_id)
            for position, asset_id in enumerate(ids[1:], start=2)
        ],
    }
    revision = Revision(
        run_id=current.run_id,
        number=current.number + 1,
        created_at=timestamp(),
        **(fields | changes),
    )
    db.add(revision)
    db.flush()
    return revision


def edit(db: Session, product_id: int, run_id: int, data: Edit) -> DraftRun:
    run, current, _ = lock_current(db, product_id, run_id, data)
    if not data.body.strip() or not data.audience.strip():
        raise HTTPException(422, "请填写正文和目标读者。")
    fields = data.model_dump(include={"title", "body", "channel", "kind", "audience"})
    fields["title"] = data.title.strip()
    fields["audience"] = data.audience.strip()
    if data.reference:
        version_id, excerpts = source(db, product_id, data.reference)
        fields["version_id"] = version_id
        fields["excerpts"] = [part.model_dump() for part in excerpts]
    if all(getattr(current, k) == value for k, value in fields.items()):
        raise HTTPException(409, "正文、稿件信息和依据都没有变化。")
    append_revision(db, current, **fields)
    return run


def decide(db: Session, product_id: int, run_id: int, data: Decision) -> DraftRun:
    run, current, status = lock_current(db, product_id, run_id, data)
    allowed = {"submit": "draft", "approve": "pending", "return": "pending"}
    if status != allowed[data.action]:
        raise HTTPException(409, "当前状态不支持此操作。只有待审核的稿件可以批准或退回。")
    reason = data.reason.strip()
    if data.action == "return" and not reason:
        raise HTTPException(422, "请填写退回原因。")
    if data.action != "return" and reason:
        raise HTTPException(422, "仅退回时需要填写原因。")
    checked = None
    if data.action == "approve" and current.pages:
        checked = list(range(1, len(current.image_ids) + 1))
        if sorted(data.checked_images or []) != checked:
            raise HTTPException(422, "请逐张核对并确认当前版本的全部配图。")
    elif data.checked_images is not None:
        raise HTTPException(422, "仅在批准多图稿件时填写逐图确认。")
    db.add(
        ReviewEvent(
            revision_id=current.id,
            action=data.action,
            reason=reason,
            created_at=timestamp(),
            checked_images=checked,
        )
    )
    db.flush()
    return run


def approved(db: Session, product_id: int, run_id: int, data: Expected) -> Revision:
    _, rev, status = lock_current(db, product_id, run_id, data)
    if status != "approved":
        raise HTTPException(403, "只有当前已批准的版本可以复制或导出。")
    return rev


def export(db: Session, product_id: int, run_id: int, data: Expected) -> Export:
    rev = approved(db, product_id, run_id, data)
    markdown = rev.kind == "短文"
    heading = ("# " if markdown else "") + rev.title + "\n\n" if rev.title else ""
    suffix = "md" if markdown else "txt"
    return Export(
        filename=f"marketflow-{run_id}-v{rev.number}.{suffix}", content=heading + rev.body
    )
