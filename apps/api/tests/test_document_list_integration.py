# ruff: noqa: F811  (fixtures are imported from another test file, then used by name)
"""What the document list says about each invoice."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import files
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_fields_integration import FakeFinder, ai, read_invoice  # noqa: F401
from test_reading_integration import JSON, client, storage, upload, work  # noqa: F401


def summary(client: TestClient, document: str) -> Any:
    listed = {item["id"]: item for item in client.get("/documents").json()}
    return listed[document]["summary"]


def test_the_list_shows_what_was_found(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    assert summary(client, document) == {
        "vendor": None,
        "total": "250.00",
        "currency": None,
        "due_date": None,
        "to_check": 0,
    }


def test_a_correction_shows_in_the_list(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)
    client.put(f"/documents/{document}/fields/total", json={"value": "275.00"})
    client.put(f"/documents/{document}/fields/due_date", json={"value": "2026-04-30"})

    shown = summary(client, document)

    assert (shown["total"], shown["due_date"]) == ("275.00", "2026-04-30")


def test_what_gemini_found_shows_and_needs_checking(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    test_client = ai(FakeFinder({"seller": {"name": "Seller Ltd"}, "due_date": "2026-04-30"}))
    # AI only counts when the document says it, so both values are in the text.
    document = upload(test_client, files.text_pdf("Seller Ltd", "Pay by 2026-04-30"))
    work(engine, database_url, storage)
    test_client.post(f"/documents/{document}/fields/ai", headers=JSON)

    shown = summary(test_client, document)

    assert shown["vendor"] == "Seller Ltd"
    assert shown["due_date"] == "2026-04-30"
    assert shown["to_check"] == 2


def test_a_document_not_read_yet_has_no_summary(client: TestClient) -> None:
    waiting = upload(client, files.text_pdf("Total: 1.00"))

    assert summary(client, waiting) is None
