"""Named, immutable brand snapshots for future layouts in a single product."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import JSON, ForeignKey, UniqueConstraint, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, Database
from app.library.service import check_product, name_key
from app.planning.brand import get_brand
from app.planning.models import ProductBrand
from app.planning.visual import Brand, BrandSettings, Line
from app.writing.schemas import PositiveID

router = APIRouter(prefix="/api/products/{product_id}/assets/templates")


class BrandTemplate(Base):
    __tablename__ = "brand_templates"
    # Template IDs must not be reused when a user deletes and recreates a preset.
    __table_args__ = (UniqueConstraint("product_id", "title_key"), {"sqlite_autoincrement": True})

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    title: Mapped[str]
    title_key: Mapped[str]
    brand: Mapped[dict[str, str]] = mapped_column(JSON)


class NewTemplate(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    title: Annotated[Line, Field(max_length=40)]
    brand: Brand


class Template(NewTemplate):
    id: int


class Library(BaseModel):
    defaults: BrandSettings
    templates: list[Template]


class Confirm(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("操作需要确认。")
        return value


class Apply(Confirm):
    version: int = Field(ge=0)


def library(db: Session, product_id: int) -> Library:
    defaults = get_brand(product_id, db)
    rows = db.scalars(
        select(BrandTemplate)
        .where(BrandTemplate.product_id == product_id)
        .order_by(BrandTemplate.id.desc())
    )
    return Library(
        defaults=defaults,
        templates=[Template.model_validate(row, from_attributes=True) for row in rows],
    )


def saved(db: Session, product_id: int) -> Library:
    db.flush()
    result = library(db, product_id)
    db.commit()
    return result


def locked(db: Session, product_id: int, template_id: int) -> BrandTemplate:
    db.execute(text("BEGIN IMMEDIATE"))
    row = db.get(BrandTemplate, template_id)
    if not row or row.product_id != product_id:
        raise HTTPException(404, "当前项目中找不到这套品牌模板，请刷新后重试。")
    return row


@router.get("")
def overview(product_id: PositiveID, db: Database) -> Library:
    db.execute(text("BEGIN"))
    return library(db, product_id)


@router.post("", status_code=201)
def create(product_id: PositiveID, body: NewTemplate, db: Database) -> Library:
    db.execute(text("BEGIN IMMEDIATE"))
    check_product(db, product_id)
    key = name_key(body.title)
    exists = select(BrandTemplate.id).where(
        BrandTemplate.product_id == product_id, BrandTemplate.title_key == key
    )
    if db.scalar(exists) is not None:
        raise HTTPException(409, "当前项目已有同名模板，请换一个名称。")
    db.add(
        BrandTemplate(
            product_id=product_id, title=body.title, title_key=key, brand=body.brand.model_dump()
        )
    )
    return saved(db, product_id)


@router.post("/{template_id}/apply")
def apply(product_id: PositiveID, template_id: PositiveID, body: Apply, db: Database) -> Library:
    row = locked(db, product_id, template_id)
    # Validate the template and the defaults together under the same writer lock.
    if get_brand(product_id, db).version != body.version:
        raise HTTPException(409, "项目默认样式已变化，请刷新模板并重新确认。")
    brand = Brand.model_validate(row.brand)
    db.merge(ProductBrand(product_id=product_id, version=body.version + 1, **brand.model_dump()))
    return saved(db, product_id)


@router.post("/{template_id}/delete")
def delete(product_id: PositiveID, template_id: PositiveID, body: Confirm, db: Database) -> Library:
    db.delete(locked(db, product_id, template_id))
    return saved(db, product_id)
