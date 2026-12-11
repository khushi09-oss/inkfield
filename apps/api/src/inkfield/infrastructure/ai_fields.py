"""The fields a language model found for each document."""

import uuid
from typing import Any

from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Engine,
    ForeignKey,
    String,
    Table,
    Uuid,
    delete,
    func,
    select,
)
from sqlalchemy.dialects import postgresql

from inkfield.infrastructure.database import metadata
from inkfield.infrastructure.documents import document_table

ai_fields_table = Table(
    "document_ai_fields",
    metadata,
    Column(
        "document_id",
        Uuid,
        ForeignKey(
            document_table.c.id, name="fk_document_ai_fields_document_id", ondelete="CASCADE"
        ),
        primary_key=True,
    ),
    Column("fields", postgresql.JSONB, nullable=False),
    Column("model", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


def save(
    connection: Connection, document_id: uuid.UUID, fields: dict[str, Any], model: str
) -> None:
    """Replace the saved fields. `readings.save_ai_fields` checks they are still current."""
    values = {"fields": fields, "model": model, "created_at": func.now()}
    statement = postgresql.insert(ai_fields_table).values(document_id=document_id, **values)
    connection.execute(statement.on_conflict_do_update(index_elements=["document_id"], set_=values))


def get(engine: Engine, document_id: uuid.UUID) -> dict[str, Any] | None:
    with engine.connect() as connection:
        row = connection.execute(
            select(ai_fields_table.c.fields).where(ai_fields_table.c.document_id == document_id)
        ).one_or_none()
    return None if row is None else dict(row[0])


def get_many(engine: Engine, document_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    columns = ai_fields_table.c
    query = select(columns.document_id, columns.fields).where(columns.document_id.in_(document_ids))
    with engine.connect() as connection:
        return {row[0]: dict(row[1]) for row in connection.execute(query)}


def forget(connection: Connection, document_id: uuid.UUID) -> None:
    """Drop saved fields, for when the document is read again and its text may change."""
    connection.execute(delete(ai_fields_table).where(ai_fields_table.c.document_id == document_id))
