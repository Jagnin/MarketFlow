from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ProductBrand(Base):
    """Defaults may change independently of the brand captured in a plan."""

    __tablename__ = "product_brands"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    version: Mapped[int]
    name: Mapped[str]
    font: Mapped[str]
    palette: Mapped[str]


class SavedPlan(Base):
    """An editable working copy. Approvals always belong to manuscript revisions."""

    __tablename__ = "saved_plans"

    revision_id: Mapped[int] = mapped_column(ForeignKey("revisions.id"), primary_key=True)
    version: Mapped[int]
    style: Mapped[str]
    shape: Mapped[str]
    pages: Mapped[list[dict]] = mapped_column(JSON)
    brand: Mapped[dict[str, str] | None] = mapped_column(JSON(none_as_null=True))


class PlanCharge(Base):
    """Accounting only. Do not persist outbound messages or raw model responses."""

    __tablename__ = "plan_charges"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revisions.id"))
    created_at: Mapped[str] = mapped_column(index=True)
    model: Mapped[str]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cost_micro: Mapped[int]
