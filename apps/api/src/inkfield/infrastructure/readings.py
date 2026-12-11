"""Records of each document's reading and its text."""

import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    ColumnElement,
    Connection,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    Update,
    Uuid,
    delete,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from inkfield.domain.documents import Document, NewDocument
from inkfield.domain.reading import FAILED, READING, WAITING, Page, Stored
from inkfield.infrastructure import ai_fields, jobs
from inkfield.infrastructure.database import metadata
from inkfield.infrastructure.documents import DocumentNotFound, document_table, insert_document


def _document_id(table: str) -> Column[uuid.UUID]:
    """A key to the document. Deleting the document deletes the row."""
    name = f"fk_{table}_document_id"
    return Column(
        "document_id",
        Uuid,
        ForeignKey(document_table.c.id, name=name, ondelete="CASCADE"),
        primary_key=True,
    )


reading_table = Table(
    "document_reading",
    metadata,
    _document_id("document_reading"),
    Column("status", String(16), nullable=False),
    Column("reason", String(32)),
    Column("run_id", Uuid, nullable=False),
    Column("reader", String(64)),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

page_table = Table(
    "document_page",
    metadata,
    _document_id("document_page"),
    Column("number", Integer, primary_key=True, autoincrement=False),
    Column("has_text", Boolean, nullable=False),
    Column("text", Text, nullable=False),
)


def _begin_run(connection: Connection, document_id: uuid.UUID) -> None:
    """Start a new run, replacing any earlier one, and queue its job in the same transaction."""
    run_id = uuid.uuid4()
    values = {"status": WAITING, "reason": None, "run_id": run_id, "updated_at": func.now()}
    statement = postgresql.insert(reading_table).values(document_id=document_id, **values)
    connection.execute(statement.on_conflict_do_update(index_elements=["document_id"], set_=values))
    connection.execute(delete(page_table).where(page_table.c.document_id == document_id))
    ai_fields.forget(connection, document_id)
    jobs.enqueue_reading(connection, document_id, run_id)


def add_document_and_queue(engine: Engine, new: NewDocument) -> Document:
    """Record an upload. A PDF is queued for reading, or nothing at all is saved."""
    with engine.begin() as connection:
        document = insert_document(connection, new)
        if new.media_type == "application/pdf":
            _begin_run(connection, new.id)
    return document


def request_reading(engine: Engine, document_id: uuid.UUID) -> None:
    try:
        with engine.begin() as connection:
            _begin_run(connection, document_id)
    except IntegrityError as error:  # Deleted since it was looked up.
        raise DocumentNotFound from error


def current_run(engine: Engine, document_id: uuid.UUID) -> uuid.UUID | None:
    with engine.connect() as connection:
        run_id: uuid.UUID | None = connection.execute(
            select(reading_table.c.run_id).where(reading_table.c.document_id == document_id)
        ).scalar_one_or_none()
    return run_id


def save_ai_fields(
    engine: Engine,
    document_id: uuid.UUID,
    run_id: uuid.UUID | None,
    fields: dict[str, Any],
    model: str,
) -> bool:
    """Save what a model found. False if the document was read again since `run_id`."""
    with engine.begin() as connection:
        # Same lock order as a run: document, then reading.
        found = connection.execute(
            select(document_table.c.id)
            .where(document_table.c.id == document_id)
            .with_for_update(read=True, key_share=True)
        ).one_or_none()
        if found is None:
            raise DocumentNotFound
        current = connection.execute(
            select(reading_table.c.run_id)
            .where(reading_table.c.document_id == document_id)
            .with_for_update(read=True)
        ).scalar_one_or_none()
        if current != run_id:
            return False
        ai_fields.save(connection, document_id, fields, model)
    return True


def _age() -> ColumnElement[Any]:
    return func.extract("epoch", func.now() - reading_table.c.updated_at)


def all_stored(engine: Engine) -> dict[uuid.UUID, Stored]:
    """The recorded state of every reading, for the document list."""
    columns = reading_table.c
    with engine.connect() as connection:
        rows = connection.execute(
            select(columns.document_id, columns.status, columns.reason, _age())
        )
        return {row[0]: Stored(row[1], row[2], float(row[3])) for row in rows}


def get_reading(engine: Engine, document_id: uuid.UUID) -> tuple[Stored | None, list[Page]]:
    with engine.connect() as connection:
        row = connection.execute(
            select(reading_table.c.status, reading_table.c.reason, _age()).where(
                reading_table.c.document_id == document_id
            )
        ).one_or_none()
        if row is None:
            return None, []
        pages = connection.execute(
            select(page_table.c.number, page_table.c.text, page_table.c.has_text)
            .where(page_table.c.document_id == document_id)
            .order_by(page_table.c.number)
        )
        return Stored(row[0], row[1], float(row[2])), [Page(*page) for page in pages]


def pages_of(engine: Engine, document_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[Page]]:
    """The pages of several documents at once, for the document list."""
    columns = page_table.c
    query = (
        select(columns.document_id, columns.number, columns.text, columns.has_text)
        .where(columns.document_id.in_(document_ids))
        .order_by(columns.document_id, columns.number)
    )
    pages: dict[uuid.UUID, list[Page]] = {}
    with engine.connect() as connection:
        for document_id, *page in connection.execute(query):
            pages.setdefault(document_id, []).append(Page(*page))
    return pages


class ReadingRecords:
    """The changes a run makes. Each applies only if the run is still the current one.

    The document and reading rows stay locked, so a newer run or a delete waits for the change.
    """

    def __init__(self, engine: Engine, reader: str) -> None:
        self._engine = engine
        self._reader = reader

    def start(self, document_id: uuid.UUID, run_id: uuid.UUID) -> str | None:
        with self._engine.begin() as connection:
            if not self._change(connection, document_id, run_id, status=READING):
                return None
            media_type: str = connection.execute(
                select(document_table.c.media_type).where(document_table.c.id == document_id)
            ).scalar_one()
        return media_type

    def finish(
        self, document_id: uuid.UUID, run_id: uuid.UUID, status: str, pages: list[Page]
    ) -> None:
        with self._engine.begin() as connection:
            if not self._change(
                connection, document_id, run_id, status=status, reader=self._reader
            ):
                return
            connection.execute(delete(page_table).where(page_table.c.document_id == document_id))
            connection.execute(
                insert(page_table),
                [
                    {
                        "document_id": document_id,
                        "number": page.number,
                        "has_text": page.has_text,
                        "text": page.text,
                    }
                    for page in pages
                ],
            )

    def fail(self, document_id: uuid.UUID, run_id: uuid.UUID, reason: str) -> None:
        with self._engine.begin() as connection:
            self._change(connection, document_id, run_id, status=FAILED, reason=reason)

    def _change(
        self, connection: Connection, document_id: uuid.UUID, run_id: uuid.UUID, **values: Any
    ) -> bool:
        # Lock the document before the reading, the order a delete takes them, so that
        # saving pages and deleting cannot each wait for the other.
        connection.execute(
            select(document_table.c.id)
            .where(document_table.c.id == document_id)
            .with_for_update(read=True, key_share=True)
        )
        statement: Update = (
            update(reading_table)
            .where(
                reading_table.c.document_id == document_id,
                reading_table.c.run_id == run_id,
                reading_table.c.status.in_([WAITING, READING]),
            )
            .values(updated_at=func.now(), **{"reason": None, **values})
        )
        changed = connection.execute(statement.returning(reading_table.c.document_id))
        return changed.one_or_none() is not None
