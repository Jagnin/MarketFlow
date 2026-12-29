from sqlalchemy import JSON, CheckConstraint, ForeignKey, LargeBinary, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class CoverAsset(Base):
    """An immutable local image. Text-only revisions share the existing asset."""

    __tablename__ = "cover_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    mime: Mapped[str]
    origin: Mapped[str]
    width: Mapped[int]
    height: Mapped[int]
    size: Mapped[int]
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("cover_assets.id"))
    layout: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True))


class RevisionImage(Base):
    """Positions after the cover point at the same immutable assets across revisions."""

    __tablename__ = "revision_images"
    __table_args__ = (
        UniqueConstraint("revision_id", "asset_id"),
        CheckConstraint("position BETWEEN 2 AND 9"),
    )

    revision_id: Mapped[int] = mapped_column(ForeignKey("revisions.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("cover_assets.id"))
    asset: Mapped[CoverAsset] = relationship()


class Revision(Base):
    """Immutable content. Its source version never advances automatically."""

    __tablename__ = "revisions"
    __table_args__ = (UniqueConstraint("run_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("draft_runs.id"))
    number: Mapped[int]
    created_at: Mapped[str]
    title: Mapped[str]
    body: Mapped[str] = mapped_column(Text, deferred=True)
    channel: Mapped[str]
    kind: Mapped[str]
    audience: Mapped[str]
    version_id: Mapped[int] = mapped_column(ForeignKey("versions.id"))
    excerpts: Mapped[list[dict]] = mapped_column(JSON, deferred=True)
    cover_id: Mapped[int | None] = mapped_column(ForeignKey("cover_assets.id"))
    pages: Mapped[list[RevisionImage]] = relationship(order_by=RevisionImage.position)

    @property
    def image_ids(self) -> list[int]:
        first = [self.cover_id] if self.cover_id is not None else []
        return first + [page.asset_id for page in self.pages]


class ReviewEvent(Base):
    __tablename__ = "review_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revisions.id"), index=True)
    action: Mapped[str]
    reason: Mapped[str]
    created_at: Mapped[str]
    checked_images: Mapped[list[int] | None] = mapped_column(JSON(none_as_null=True))
