# ruff: noqa: F811  (fixtures are imported from another test file, then used by name)
"""A person's corrections to the fields, against a real database and a real reading job."""

import uuid
from pathlib import Path
from typing import Any

import files
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_fields_integration import read_invoice
from test_reading_integration import JSON, client, storage, upload, work  # noqa: F401


def correct(client: TestClient, document: str, key: str, value: str | None) -> Any:
    return client.put(f"/documents/{document}/fields/{key}", json={"value": value})


def field(client: TestClient, document: str, key: str) -> Any:
    return client.get(f"/documents/{document}/fields").json()["fields"][key]


def corrections(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        query = text("SELECT key, value, original FROM document_correction ORDER BY key")
        return [tuple(row) for row in connection.execute(query)]


def test_a_correction_wins_and_is_marked(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    response = correct(client, document, "total", " 275.00 ")

    assert response.status_code == 200
    expected = {"status": "found", "value": "275.00", "method": "person"}
    assert response.json()["fields"]["total"] == expected
    assert field(client, document, "total") == expected


def test_a_missing_field_can_be_filled_in(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    correct(client, document, "invoice_date", "2026-03-05")

    body = client.get(f"/documents/{document}/fields").json()
    assert body["fields"]["invoice_date"]["value"] == "2026-03-05"
    assert "invoice_date" not in {problem["location"] for problem in body["review"]}


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_field_can_be_marked_as_not_on_the_document(
    client: TestClient, engine: Engine, database_url: str, storage: Path, value: str | None
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    assert correct(client, document, "total", value).status_code == 200

    assert field(client, document, "total") == {
        "status": "not_found",
        "value": None,
        "method": "person",
    }


def test_undo_brings_back_what_was_found(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)
    correct(client, document, "total", "275.00")

    response = client.delete(f"/documents/{document}/fields/total")

    assert response.status_code == 200
    assert response.json()["fields"]["total"]["value"] == "250.00"
    assert response.json()["fields"]["total"]["method"] == "rules"
    assert corrections(engine) == []


def test_the_first_original_is_kept(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    correct(client, document, "total", "275.00")
    correct(client, document, "total", "300.00")

    [(key, value, original)] = corrections(engine)
    assert (key, value, original["value"]) == ("total", "300.00", "250.00")


def test_corrections_survive_reading_again(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)
    correct(client, document, "total", "275.00")

    assert client.post(f"/documents/{document}/reading", headers=JSON).status_code == 202
    work(engine, database_url, storage)

    assert field(client, document, "total")["value"] == "275.00"


def test_deleting_a_document_deletes_its_corrections(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = read_invoice(client, engine, database_url, storage)
    correct(client, document, "total", "275.00")

    assert client.delete(f"/documents/{document}").status_code == 204

    assert corrections(engine) == []


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("invoice_date", "5 March"),
        ("total", "about ten"),
        ("currency", "euros"),
        ("invoice_number", "x" * 2001),
        ("invoice_number", "a\x00b"),
    ],
)
def test_a_value_that_does_not_fit_is_refused(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    key: str,
    value: str,
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    response = correct(client, document, key, value)

    assert response.status_code == 422
    assert response.json()["problems"][0]["message"]
    assert corrections(engine) == []


@pytest.mark.parametrize("key", ["seller", "line_items", "made_up"])
def test_only_simple_fields_can_be_corrected(
    client: TestClient, engine: Engine, database_url: str, storage: Path, key: str
) -> None:
    document = read_invoice(client, engine, database_url, storage)

    assert correct(client, document, key, "x").status_code == 404
    assert corrections(engine) == []


def test_a_document_that_is_not_read_or_not_there(client: TestClient) -> None:
    unread = upload(client, files.text_pdf("Invoice No: INV-9"))

    assert correct(client, unread, "total", "1.00").status_code == 409
    assert correct(client, str(uuid.uuid4()), "total", "1.00").status_code == 404
