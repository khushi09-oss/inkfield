import uuid

import pytest
from sqlalchemy import Engine

from inkfield.domain.documents import NewDocument
from inkfield.infrastructure.documents import (
    DocumentNotFound,
    add_document,
    delete_document,
    get_document,
    list_documents,
)


def new(filename: str | None = "a.pdf") -> NewDocument:
    return NewDocument(
        id=uuid.uuid4(),
        filename=filename,
        media_type="application/pdf",
        size_bytes=10,
        page_count=1,
        width=None,
        height=None,
        sha256="0" * 64,
    )


def test_add_read_list_and_delete(engine: Engine) -> None:
    first = add_document(engine, new("चालान.pdf"))
    second = add_document(engine, new(None))

    assert get_document(engine, first.id) == first
    assert first.filename == "चालान.pdf" and first.created_at.tzinfo is not None
    assert [d.id for d in list_documents(engine)] == [second.id, first.id]  # Newest first.

    delete_document(engine, first.id)

    assert [d.id for d in list_documents(engine)] == [second.id]
    with pytest.raises(DocumentNotFound):
        get_document(engine, first.id)
    with pytest.raises(DocumentNotFound):
        delete_document(engine, first.id)
