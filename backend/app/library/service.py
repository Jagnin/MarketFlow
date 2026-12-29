import unicodedata

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .markdown import Upload
from .models import Document, Product, Version
from .schemas import DocumentInfo, Imported, VersionInfo


def name_key(name: str) -> str:
    return unicodedata.normalize("NFKC", name).casefold().strip()


def create_product(db: Session, name: str, *, demo: bool = False) -> Product:
    key = name_key(name)
    if db.scalar(select(Product.id).where(Product.name_key == key)) is not None:
        raise HTTPException(409, "已有同名项目，请换一个名称。")
    product = Product(name=name, name_key=key, demo=demo)
    db.add(product)
    db.flush()
    return product


def check_product(db: Session, product_id: int) -> None:
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "找不到这个项目。")


def list_documents(db: Session, product_id: int) -> list[DocumentInfo]:
    check_product(db, product_id)
    query = (
        select(Document, Version)
        .join(Version)
        .where(Document.product_id == product_id)
        .order_by(Version.id.desc())
    )
    documents: dict[int, DocumentInfo] = {}
    for document, version in db.execute(query):
        if document.id not in documents:
            documents[document.id] = DocumentInfo(id=document.id, name=document.name, versions=[])
        documents[document.id].versions.append(VersionInfo.model_validate(version))
    return list(documents.values())


def get_version(db: Session, product_id: int, document_id: int, number: int) -> Version:
    version = db.scalar(
        select(Version)
        .join(Document)
        .where(
            Document.product_id == product_id,
            Document.id == document_id,
            Version.number == number,
        )
    )
    if version is None:
        raise HTTPException(404, "在当前项目中找不到这份资料的指定版本。")
    return version


def import_version(
    db: Session, product_id: int, upload: Upload, document_id: int | None = None
) -> Imported:
    check_product(db, product_id)
    scope = Document.product_id == product_id
    if document_id is not None:
        document = db.scalar(select(Document).where(scope, Document.id == document_id))
        if document is None:
            raise HTTPException(404, "在当前项目中找不到这份资料。")

    duplicate = db.execute(
        select(Document.name, Version.number)
        .join(Version)
        .where(scope, Version.digest == upload.digest)
    ).first()
    if duplicate:
        raise HTTPException(
            409, f"内容已存在于 {duplicate.name} 的 v{duplicate.number}，未重复导入。"
        )

    if document_id is None:
        key = name_key(upload.filename)
        if db.scalar(select(Document.id).where(scope, Document.name_key == key)):
            raise HTTPException(409, "当前项目已有同名文件。请在原资料中选择「添加版本」。")
        document = Document(product_id=product_id, name=upload.filename, name_key=key)
        db.add(document)
        db.flush()
        number = 1
    else:
        latest = db.scalar(
            select(func.max(Version.number)).where(Version.document_id == document.id)
        )
        number = (latest or 0) + 1

    db.add(
        Version(
            document_id=document.id,
            number=number,
            filename=upload.filename,
            title=upload.title,
            source=upload.source,
            size=upload.size,
            sections=upload.sections,
            digest=upload.digest,
            markdown=upload.text,
        )
    )
    db.flush()
    return Imported(document_id=document.id, number=number)
