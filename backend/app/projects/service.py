"""Read project identity and preferences together, including on confirmation rechecks."""

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.library.models import Product
from app.library.service import name_key

from .models import ProjectProfile
from .schemas import EditProfile, Preferences, Profile


def initialize(db: Session, product_id: int, preferences: Preferences) -> None:
    """Join the caller's creation transaction. Legacy name-only creates skip this step."""
    db.add(ProjectProfile(product_id=product_id, revision=1, preferences=preferences.model_dump()))


def _load(db: Session, product_id: int) -> tuple[Product, ProjectProfile | None]:
    # A session may still have cached objects after a previous transaction.
    row = db.execute(
        select(Product, ProjectProfile)
        .outerjoin(ProjectProfile, ProjectProfile.product_id == Product.id)
        .where(Product.id == product_id)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "找不到这个项目。")
    return row.Product, row.ProjectProfile


def _profile(product: Product, saved: ProjectProfile | None) -> Profile:
    if saved:
        return Profile(name=product.name, revision=saved.revision, **saved.preferences)
    return Profile(
        name=product.name,
        revision=0,
        scene="自定义项目",
        goal="",
        audience="",
        tone="",
        language="中文",
        channels=[],
        preference="",
    )


def current(db: Session, product_id: int) -> Profile:
    """One statement, using the caller's transaction. A read never creates settings."""
    return _profile(*_load(db, product_id))


def save(db: Session, product_id: int, body: EditProfile) -> Profile:
    db.execute(text("BEGIN IMMEDIATE"))
    product, saved = _load(db, product_id)
    before = _profile(product, saved)
    if body.revision != before.revision:
        raise HTTPException(409, "项目配置已变化，请刷新后重新核对。")
    if body.model_dump() == before.model_dump():
        db.commit()
        return before

    if body.name != product.name:
        key = name_key(body.name)
        if db.scalar(select(Product.id).where(Product.id != product_id, Product.name_key == key)):
            raise HTTPException(409, "已有同名项目，请换一个名称。")
        product.name, product.name_key = body.name, key

    preferences = body.model_dump(exclude={"name", "revision"})
    if saved is None:
        saved = ProjectProfile(product_id=product_id)
        db.add(saved)
    saved.revision = before.revision + 1
    saved.preferences = preferences
    result = _profile(product, saved)
    db.commit()
    return result
