"""The fields route, against a real database and a real reading job."""

import uuid
from pathlib import Path

import files
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_reading_integration import client, storage, upload, work  # noqa: F401


def test_fields_come_from_the_text_that_was_read(
    client: TestClient,  # noqa: F811
    engine: Engine,
    database_url: str,
    storage: Path,  # noqa: F811
) -> None:
    document = upload(client, files.text_pdf("Invoice No: INV-9", "Total: 250.00"))
    work(engine, database_url, storage)

    response = client.get(f"/documents/{document}/fields")

    assert response.status_code == 200
    body = response.json()
    assert body["fields"]["invoice_number"]["value"] == "INV-9"
    assert body["fields"]["invoice_number"]["source"] == {"page": 1}
    assert body["fields"]["total"]["value"] == "250.00"
    assert body["fields"]["total"]["source"] == {"page": 2}
    assert body["fields"]["buyer"] == {"status": "not_found", "value": None}
    assert body["definition"]["fields"][0]["key"] == "invoice_number"
    # Required fields the rules could not find are flagged for a person to look at.
    flagged = {problem["location"] for problem in body["review"]}
    assert {"invoice_date", "seller"} <= flagged
    assert "invoice_number" not in flagged


def test_fields_wait_until_the_document_is_read(client: TestClient) -> None:  # noqa: F811
    document = upload(client, files.text_pdf("Invoice No: INV-9"))

    assert client.get(f"/documents/{document}/fields").status_code == 409


def test_a_scan_has_no_fields_yet(
    client: TestClient,  # noqa: F811
    engine: Engine,
    database_url: str,
    storage: Path,  # noqa: F811
) -> None:
    photo = upload(client, files.image("PNG"), "image/png")
    scan = upload(client, files.text_pdf(""))
    work(engine, database_url, storage)

    assert client.get(f"/documents/{photo}/fields").status_code == 409
    assert client.get(f"/documents/{scan}/fields").status_code == 409


def test_a_document_that_is_not_there(client: TestClient) -> None:  # noqa: F811
    assert client.get(f"/documents/{uuid.uuid4()}/fields").status_code == 404
