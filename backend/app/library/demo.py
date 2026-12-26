"""Opt-in via configuration, only on an empty workspace. No external content."""

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.config import ROOT

from .markdown import parse_upload
from .models import Product
from .service import create_product, import_version


def seed_examples(engine: Engine) -> None:
    examples = ROOT / "examples"
    with Session(engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        if db.scalar(select(Product.id).limit(1)) is not None:
            return

        def sample(path: str):
            file = examples / path
            return parse_upload(file.name, "虚构示例 · 产品手册", file.read_bytes())

        pine = create_product(db, "松页笔记", demo=True)
        sun = create_product(db, "晴格清单", demo=True)
        import_version(db, pine.id, sample("pine-notes/faq.md"))
        import_version(db, pine.id, sample("pine-notes/getting-started.md"))
        guide = import_version(db, pine.id, sample("pine-notes/guide.md"))
        import_version(db, pine.id, sample("pine-notes/guide-update.md"), guide.document_id)
        import_version(db, sun.id, sample("sun-list/guide.md"))
