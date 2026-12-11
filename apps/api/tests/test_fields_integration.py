# ruff: noqa: F811  (fixtures are imported from another test file, then used by name)
"""The fields route, against a real database and a real reading job."""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import files
import pytest
from conftest import local_client
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_reading_integration import JSON, client, storage, upload, work  # noqa: F401

from inkfield.domain.ai_fields import FieldFinder, FinderError
from inkfield.main import create_app
from inkfield.settings import Settings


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


class FakeFinder:
    """Stands in for Gemini: records what it was asked and gives a fixed answer."""

    def __init__(self, answer: object = None, error: str | None = None) -> None:
        self.answer = answer
        self.error = error
        self.prompts: list[str] = []

    def find(self, prompt: str) -> object:
        self.prompts.append(prompt)
        if self.error:
            raise FinderError(self.error)
        return self.answer


@pytest.fixture
def ai(engine: Engine, database_url: str, storage: Path) -> Iterator[Callable[..., TestClient]]:
    settings = Settings(database_url=database_url, storage_dir=storage, _env_file=None)
    clients: list[TestClient] = []

    def make(finder: FieldFinder | None) -> TestClient:
        test_client = local_client(create_app(settings, finder))
        test_client.__enter__()
        clients.append(test_client)
        return test_client

    yield make
    for test_client in clients:
        test_client.__exit__(None, None, None)


def read_invoice(client: TestClient, engine: Engine, database_url: str, storage: Path) -> str:
    document = upload(client, files.text_pdf("Seller Ltd", "Invoice No: INV-9", "Total: 250.00"))
    work(engine, database_url, storage)
    return document


def test_gemini_is_off_unless_switched_on(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    client = ai(None)
    document = read_invoice(client, engine, database_url, storage)

    assert client.get(f"/documents/{document}/fields").json()["ai"] == {
        "available": False,
        "ran": False,
    }
    assert client.post(f"/documents/{document}/fields/ai", headers=JSON).status_code == 503


def test_gemini_fills_gaps_and_the_rules_win(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    finder = FakeFinder(
        {
            "invoice_number": "WRONG-1",  # Not asked: the rules already found it.
            "total": "999.00",  # Not asked either.
            "seller": {"name": "Seller Ltd"},
            "buyer": "not an object",  # Does not fit, so dropped.
        }
    )
    client = ai(finder)
    document = read_invoice(client, engine, database_url, storage)

    response = client.post(f"/documents/{document}/fields/ai", headers=JSON)

    assert response.status_code == 200
    body = response.json()
    assert body["fields"]["invoice_number"]["value"] == "INV-9"
    assert body["fields"]["invoice_number"]["method"] == "rules"
    assert body["fields"]["total"]["value"] == "250.00"
    assert body["fields"]["seller"]["method"] == "gemini"
    assert body["fields"]["seller"]["value"]["name"]["value"] == "Seller Ltd"
    assert body["fields"]["buyer"] == {"status": "not_found", "value": None}
    assert body["ai"] == {"available": True, "ran": True}
    assert "seller" not in {problem["location"] for problem in body["review"]}
    assert len(finder.prompts) == 1
    assert "Seller Ltd" in finder.prompts[0]  # The document text was sent...
    assert "invoice_number (" not in finder.prompts[0]  # ...but not for fields already found.
    # The saved answer comes back on the next visit without asking again.
    again = client.get(f"/documents/{document}/fields").json()
    assert again["fields"]["seller"]["method"] == "gemini"
    assert len(finder.prompts) == 1


def test_a_gemini_failure_saves_nothing(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    client = ai(FakeFinder(error="Gemini could not be reached."))
    document = read_invoice(client, engine, database_url, storage)

    response = client.post(f"/documents/{document}/fields/ai", headers=JSON)

    assert response.status_code == 502
    assert response.json()["detail"] == "Gemini could not be reached."
    after = client.get(f"/documents/{document}/fields").json()
    assert after["ai"]["ran"] is False
    assert after["fields"]["invoice_number"]["method"] == "rules"


def test_gemini_is_not_asked_before_the_document_is_read(
    ai: Callable[..., TestClient],
) -> None:
    finder = FakeFinder({})
    client = ai(finder)
    document = upload(client, files.text_pdf("Invoice No: INV-9"))

    assert client.post(f"/documents/{document}/fields/ai", headers=JSON).status_code == 409
    assert finder.prompts == []


def test_reading_again_clears_what_gemini_found(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    client = ai(FakeFinder({"seller": {"name": "Seller Ltd"}}))
    document = read_invoice(client, engine, database_url, storage)
    client.post(f"/documents/{document}/fields/ai", headers=JSON)
    assert ai_count(engine) == 1

    assert client.post(f"/documents/{document}/reading", headers=JSON).status_code == 202

    assert ai_count(engine) == 0


def test_an_answer_about_an_old_reading_is_not_saved(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    class ReadsAgainMeanwhile(FakeFinder):
        def find(self, prompt: str) -> object:
            assert client.post(f"/documents/{document}/reading", headers=JSON).status_code == 202
            work(engine, database_url, storage)
            return super().find(prompt)

    client = ai(ReadsAgainMeanwhile({"seller": {"name": "Seller Ltd"}}))
    document = read_invoice(client, engine, database_url, storage)

    response = client.post(f"/documents/{document}/fields/ai", headers=JSON)

    assert response.status_code == 409
    assert ai_count(engine) == 0


def test_deleting_a_document_deletes_what_gemini_found(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    client = ai(FakeFinder({"seller": {"name": "Seller Ltd"}}))
    document = read_invoice(client, engine, database_url, storage)
    client.post(f"/documents/{document}/fields/ai", headers=JSON)

    assert client.delete(f"/documents/{document}").status_code == 204

    assert ai_count(engine) == 0


def test_asking_gemini_about_a_document_that_is_not_there(
    ai: Callable[..., TestClient],
) -> None:
    assert (
        ai(FakeFinder({})).post(f"/documents/{uuid.uuid4()}/fields/ai", headers=JSON).status_code
        == 404
    )


def ai_count(engine: Engine) -> int:
    with engine.connect() as connection:
        number: int = connection.execute(
            text("SELECT count(*) FROM document_ai_fields")
        ).scalar_one()
    return number


def test_ai_cannot_make_up_a_value_or_settle_an_unclear_date(
    ai: Callable[..., TestClient], engine: Engine, database_url: str, storage: Path
) -> None:
    client = ai(FakeFinder({"due_date": "2026-03-04", "purchase_order_reference": "MADE-UP-9"}))
    document = upload(client, files.text_pdf("Due Date: 03/04/2026"))
    work(engine, database_url, storage)

    body = client.post(f"/documents/{document}/fields/ai", headers=JSON).json()

    assert body["fields"]["due_date"]["status"] == "unreadable"
    assert body["fields"]["due_date"]["raw_text"] == "03/04/2026"
    assert body["fields"]["purchase_order_reference"]["status"] == "unreadable"
    assert body["suggestions"] == {
        "due_date": "2026-03-04",
        "purchase_order_reference": "MADE-UP-9",
    }
