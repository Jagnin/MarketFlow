from typing import Annotated

from fastapi import APIRouter, Form, UploadFile
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import Database
from app.projects.service import initialize

from . import service
from .markdown import MAX_BYTES, parse_upload, read_blocks
from .models import Product
from .schemas import CreateProduct, DocumentInfo, Imported, ProductInfo

router = APIRouter(prefix="/api/products")


Source = Annotated[str, Form(max_length=300)]


@router.get("")
def products(db: Database) -> list[ProductInfo]:
    return [ProductInfo.model_validate(p) for p in db.scalars(select(Product).order_by(Product.id))]


@router.post("", status_code=201)
def add_product(body: CreateProduct, db: Database) -> ProductInfo:
    db.execute(text("BEGIN IMMEDIATE"))
    product = service.create_product(db, body.name)
    if body.profile is not None:
        initialize(db, product.id, body.profile)
    db.commit()
    return ProductInfo.model_validate(product)


@router.get("/{product_id}/documents")
def documents(product_id: int, db: Database) -> list[DocumentInfo]:
    return service.list_documents(db, product_id)


def save(
    db: Session, product_id: int, file: UploadFile, source: str, document_id: int | None = None
) -> Imported:
    upload = parse_upload(file.filename or "", source, file.file.read(MAX_BYTES + 1))
    # Acquire the SQLite write lock before checking duplicates and assigning a version.
    db.execute(text("BEGIN IMMEDIATE"))
    result = service.import_version(db, product_id, upload, document_id)
    db.commit()
    return result


@router.post("/{product_id}/documents", status_code=201)
def add_document(product_id: int, file: UploadFile, db: Database, source: Source = "") -> Imported:
    return save(db, product_id, file, source)


@router.post("/{product_id}/documents/{document_id}/versions", status_code=201)
def add_version(
    product_id: int, document_id: int, file: UploadFile, db: Database, source: Source = ""
) -> Imported:
    return save(db, product_id, file, source, document_id)


@router.get("/{product_id}/documents/{document_id}/versions/{number}")
def version(product_id: int, document_id: int, number: int, db: Database):
    snapshot = service.get_version(db, product_id, document_id, number)
    return {"markdown": snapshot.markdown, "blocks": read_blocks(snapshot.markdown)}
