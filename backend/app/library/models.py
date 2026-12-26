from datetime import UTC, datetime

from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    name_key: Mapped[str] = mapped_column(unique=True)
    demo: Mapped[bool] = mapped_column(default=False)


class Document(Base):
    """Stable identity even if a later upload uses a different filename."""

    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("product_id", "name_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    name: Mapped[str]
    name_key: Mapped[str]


class Version(Base):
    __tablename__ = "versions"
    __table_args__ = (
        UniqueConstraint("document_id", "number"),
        UniqueConstraint("document_id", "digest"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    number: Mapped[int]
    filename: Mapped[str]
    title: Mapped[str]
    source: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=lambda: datetime.now(UTC).isoformat())
    size: Mapped[int]
    sections: Mapped[int]
    digest: Mapped[str]
    markdown: Mapped[str] = mapped_column(Text, deferred=True)
