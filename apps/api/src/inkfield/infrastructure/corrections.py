"""The corrections people made. Kept apart from what was found, so reading again keeps them."""

import uuid
from typing import Any

from sqlalchemy import (
    Column,
    DateTime,
    Engine,
    ForeignKey,
    String,
    Table,
    Text,
    Uuid,
    delete,
    func,
    select,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from inkfield.infrastructure.database import metadata
from inkfield.infrastructure.documents import DocumentNotFound, document_table

correction_table = Table(
    "document_correction",
    metadata,
    Column(
        "document_id",
        Uuid,
        ForeignKey(
            document_table.c.id, name="fk_document_correction_document_id", ondelete="CASCADE"
        ),
        primary_key=True,
    ),
    Column("key", String(64), primary_key=True),
    Column("value", Text, nullable=True),  # NULL: the person says it is not on the document.
    # What was shown before the first correction, to measure later what gets corrected.
    Column("original", postgresql.JSONB, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


def get(engine: Engine, document_id: uuid.UUID) -> dict[str, str | None]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(correction_table.c.key, correction_table.c.value).where(
                correction_table.c.document_id == document_id
            )
        )
        return {row[0]: row[1] for row in rows}


def get_many(
    engine: Engine, document_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, str | None]]:
    columns = correction_table.c
    query = select(columns.document_id, columns.key, columns.value).where(
        columns.document_id.in_(document_ids)
    )
    corrections: dict[uuid.UUID, dict[str, str | None]] = {}
    with engine.connect() as connection:
        for document_id, key, value in connection.execute(query):
            corrections.setdefault(document_id, {})[key] = value
    return corrections


def save(
    engine: Engine,
    document_id: uuid.UUID,
    key: str,
    value: str | None,
    original: dict[str, Any],
) -> None:
    statement = postgresql.insert(correction_table).values(
        document_id=document_id, key=key, value=value, original=original
    )
    try:
        with engine.begin() as connection:
            connection.execute(
                statement.on_conflict_do_update(
                    index_elements=["document_id", "key"],
                    set_={"value": value, "updated_at": func.now()},  # `original` stays.
                )
            )
    except IntegrityError as error:  # Deleted since it was looked up.
        raise DocumentNotFound from error


def remove(engine: Engine, document_id: uuid.UUID, key: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            delete(correction_table).where(
                correction_table.c.document_id == document_id, correction_table.c.key == key
            )
        )
