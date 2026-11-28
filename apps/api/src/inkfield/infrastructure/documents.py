"""Records of uploaded files."""

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Engine,
    Integer,
    String,
    Table,
    Uuid,
    delete,
    func,
    insert,
    select,
)

from inkfield.infrastructure.database import metadata

document_table = Table(
    "document",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("filename", String(255)),
    Column("media_type", String(32), nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("page_count", Integer, nullable=False),
    Column("width", Integer),
    Column("height", Integer),
    Column("sha256", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


class DocumentNotFound(Exception):
    pass


@dataclass(frozen=True)
class NewDocument:
    id: uuid.UUID
    filename: str | None
    media_type: str
    size_bytes: int
    page_count: int
    width: int | None
    height: int | None
    sha256: str


@dataclass(frozen=True)
class Document(NewDocument):
    created_at: datetime


def add_document(engine: Engine, new: NewDocument) -> Document:
    values = asdict(new)
    with engine.begin() as connection:
        created = connection.execute(
            insert(document_table).values(values).returning(document_table.c.created_at)
        ).scalar_one()
    return Document(**values, created_at=created)


def list_documents(engine: Engine) -> list[Document]:
    query = select(document_table).order_by(document_table.c.created_at.desc())
    with engine.connect() as connection:
        return [Document(**row) for row in connection.execute(query).mappings()]


def get_document(engine: Engine, document_id: uuid.UUID) -> Document:
    query = select(document_table).where(document_table.c.id == document_id)
    with engine.connect() as connection:
        row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise DocumentNotFound
    return Document(**row)


def delete_document(engine: Engine, document_id: uuid.UUID) -> None:
    with engine.begin() as connection:
        result = connection.execute(
            delete(document_table)
            .where(document_table.c.id == document_id)
            .returning(document_table.c.id)
        )
        if result.one_or_none() is None:
            raise DocumentNotFound
