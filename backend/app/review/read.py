"""The board and the review page derive status from the same saved events."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, undefer

from app.library.models import Document, Version
from app.writing.models import DraftRun
from app.writing.service import monthly_charges, timestamp

from .models import CoverAsset, ReviewEvent, Revision, RevisionImage
from .schemas import Board, Card, Cover, Manuscript, Snapshot, Status

STATES: dict[str, Status] = {"submit": "pending", "return": "draft", "approve": "approved"}


def latest_source():
    return (
        select(func.max(Version.number))
        .where(Version.document_id == Document.id)
        .correlate(Document)
        .scalar_subquery()
    )


def cards(db: Session, product_id: int, topic_id: int | None = None) -> list[Card]:
    newest = select(func.max(Revision.id)).group_by(Revision.run_id)
    last_event = (
        select(func.max(ReviewEvent.id))
        .where(ReviewEvent.revision_id == Revision.id)
        .correlate(Revision)
        .scalar_subquery()
    )
    query = (
        select(DraftRun, Revision, Version.number, latest_source(), ReviewEvent)
        .select_from(Revision)
        .join(DraftRun, Revision.run_id == DraftRun.id)
        .join(Version, Revision.version_id == Version.id)
        .join(Document)
        .outerjoin(ReviewEvent, ReviewEvent.id == last_event)
        .options(selectinload(Revision.pages))
        .where(Document.product_id == product_id, Revision.id.in_(newest))
    )
    if topic_id is not None:
        query = query.where(func.coalesce(DraftRun.topic_id, DraftRun.id) == topic_id)
    result = [
        Card(
            id=run.id,
            topic_id=run.topic_id or run.id,
            topic=run.brief["topic"],
            model=run.model,
            revision=rev.number,
            title=rev.title,
            channel=rev.channel,
            kind=rev.kind,
            audience=rev.audience,
            event_id=event.id if event else 0,
            status=STATES[event.action] if event else "draft",
            reason=event.reason if event else "",
            created_at=run.created_at,
            updated_at=event.created_at if event else rev.created_at,
            number=number,
            latest=latest,
            has_cover=rev.cover_id is not None,
            image_count=len(rev.image_ids),
        )
        for run, rev, number, latest, event in db.execute(query)
    ]
    return sorted(result, key=lambda c: (c.updated_at, c.id), reverse=True)


def board(db: Session, product_id: int) -> Board:
    now = timestamp()
    charges = monthly_charges(now, product_id).c
    total = func.sum(charges.cost_micro)
    estimated, held = db.execute(
        select(
            total.filter(charges.input_tokens.is_not(None)),
            total.filter(charges.input_tokens.is_(None)),
        )
    ).one()
    return Board(
        cards=cards(db, product_id),
        today=now[:10],
        estimated_micro=estimated or 0,
        held_micro=held or 0,
    )


def get_run(db: Session, product_id: int, run_id: int) -> DraftRun:
    run = db.scalar(
        select(DraftRun)
        .join(Version)
        .join(Document)
        .where(DraftRun.id == run_id, Document.product_id == product_id, DraftRun.state == "draft")
    )
    if run is None:
        raise HTTPException(404, "当前项目下没有这份稿件。")
    return run


def manuscript(db: Session, product_id: int, run: DraftRun) -> Manuscript:
    related = cards(db, product_id, run.topic_id or run.id)
    card = next(c for c in related if c.id == run.id)
    events = defaultdict(list)
    for event in db.scalars(
        select(ReviewEvent).join(Revision).where(Revision.run_id == run.id).order_by(ReviewEvent.id)
    ):
        events[event.revision_id].append(event)
    versions = (
        select(Revision, Version, latest_source(), CoverAsset)
        .select_from(Revision)
        .join(Version)
        .join(Document)
        .outerjoin(CoverAsset, Revision.cover_id == CoverAsset.id)
        .options(
            undefer(Revision.body),
            undefer(Revision.excerpts),
            selectinload(Revision.pages).joinedload(RevisionImage.asset),
        )
        .where(Revision.run_id == run.id, Document.product_id == product_id)
        .order_by(Revision.number)
    )
    # Assign keys by first appearance. Reordering or appending revisions never
    # renumbers an old image. Neither global IDs nor image bytes leave the model.
    seen: dict[int, Cover] = {}

    def snapshot_image(asset: CoverAsset) -> Cover:
        if asset.id not in seen:
            seen[asset.id] = Cover(
                image_key=len(seen) + 1,
                mime=asset.mime,
                origin=asset.origin,
                width=asset.width,
                height=asset.height,
                size=asset.size,
                layout=asset.layout,
            )
        return seen[asset.id]

    history = []
    for rev, v, latest, cover in db.execute(versions):
        first = snapshot_image(cover) if cover else None
        images = [first] if first else []
        images.extend(snapshot_image(page.asset) for page in rev.pages)
        history.append(
            Snapshot(
                revision=rev.number,
                created_at=rev.created_at,
                body=rev.body,
                title=rev.title,
                audience=rev.audience,
                channel=rev.channel,
                kind=rev.kind,
                document_id=v.document_id,
                number=v.number,
                latest=latest,
                filename=v.filename,
                source=v.source,
                excerpts=rev.excerpts,
                events=events[rev.id],
                cover=first,
                images=images,
            )
        )
    history.reverse()
    return Manuscript(card=card, history=history, related=related)
