"""Upload, queue, worker and status together, against a real database."""

import logging
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import files
import procrastinate.exceptions
import pytest
from conftest import local_client
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, func, make_url, select, text

from inkfield import worker
from inkfield.domain.reading import Page, Unreadable
from inkfield.infrastructure import documents as records
from inkfield.infrastructure import jobs, readings
from inkfield.infrastructure.documents import document_table
from inkfield.infrastructure.storage import FileStore, StorageUnavailable
from inkfield.main import create_app
from inkfield.settings import Settings

JSON = {"content-type": "application/json"}


@pytest.fixture
def storage(tmp_path: Path) -> Path:
    return tmp_path / "documents"


@pytest.fixture
def client(engine: Engine, database_url: str, storage: Path) -> Iterator[TestClient]:
    settings = Settings(database_url=database_url, storage_dir=storage, _env_file=None)
    with local_client(create_app(settings)) as test_client:
        yield test_client


def upload(client: TestClient, content: bytes, media_type: str = "application/pdf") -> str:
    response = client.post("/documents", content=content, headers={"content-type": media_type})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def reading(client: TestClient, document: str) -> dict[str, Any]:
    response = client.get(f"/documents/{document}/reading")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def state(client: TestClient, document: str) -> tuple[str, str | None]:
    body = reading(client, document)
    return body["status"], body["reason"]


def work(engine: Engine, database_url: str, storage: Path) -> None:
    """Run a real worker until the queue is empty."""
    app = worker.build_app(make_url(database_url), engine, FileStore(storage), retry_wait=0)
    jobs.run_worker(app, wait=False)


def count(engine: Engine, table: str) -> int:
    queries = {
        "jobs": "SELECT count(*) FROM procrastinate_jobs",
        "readings": "SELECT count(*) FROM document_reading",
        "pages": "SELECT count(*) FROM document_page",
    }
    with engine.connect() as connection:
        number: int = connection.execute(text(queries[table])).scalar_one()
    return number


def test_a_pdf_waits_after_upload(client: TestClient, engine: Engine) -> None:
    document = upload(client, files.text_pdf("Invoice 42"))

    assert reading(client, document) == {"status": "waiting", "reason": None, "pages": []}
    assert count(engine, "jobs") == 1


def test_an_image_needs_text_recognition(client: TestClient, engine: Engine) -> None:
    document = upload(client, files.image("PNG"), "image/png")

    assert state(client, document) == ("needs_ocr", None)
    assert count(engine, "jobs") == 0


def test_the_worker_saves_the_text(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("Invoice 42", ""))

    work(engine, database_url, storage)

    body = reading(client, document)
    assert (body["status"], body["reason"]) == ("done", None)
    assert [(p["number"], p["text"].strip(), p["has_text"]) for p in body["pages"]] == [
        (1, "Invoice 42", True),
        (2, "", False),
    ]


def test_a_pdf_without_text_needs_text_recognition(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.pdf(2))

    work(engine, database_url, storage)

    assert state(client, document) == ("needs_ocr", None)


def test_a_file_that_cannot_be_read_fails(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("x"))
    (storage / "files" / f"{document}.pdf").write_bytes(b"%PDF-1.7\nspoiled")

    work(engine, database_url, storage)

    assert state(client, document) == ("failed", "damaged_file")


def test_a_missing_file_fails(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("x"))
    (storage / "files" / f"{document}.pdf").unlink()

    work(engine, database_url, storage)

    assert state(client, document) == ("failed", "file_missing")


def test_only_the_latest_run_does_the_work(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = upload(client, files.text_pdf("x"))
    assert client.post(f"/documents/{document}/reading", headers=JSON).status_code == 202
    calls: list[Path] = []

    def read(path: Path, **_: Any) -> list[Page]:
        calls.append(path)
        return [Page(1, "new", True)]

    monkeypatch.setattr(worker, "read_pdf", read)

    work(engine, database_url, storage)

    assert len(calls) == 1
    assert state(client, document) == ("done", None)


def test_a_deleted_document_leaves_nothing(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("x"))
    assert client.delete(f"/documents/{document}").status_code == 204

    work(engine, database_url, storage)

    assert (count(engine, "readings"), count(engine, "pages")) == (0, 0)


def test_deleting_during_reading_leaves_nothing(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upload(client, files.text_pdf("x"))

    def read(path: Path, **_: Any) -> list[Page]:
        with engine.begin() as connection:
            connection.execute(delete(document_table))
        return [Page(1, "late", True)]

    monkeypatch.setattr(worker, "read_pdf", read)

    work(engine, database_url, storage)

    assert (count(engine, "readings"), count(engine, "pages")) == (0, 0)
    with engine.connect() as connection:
        status = connection.execute(text("SELECT status FROM procrastinate_jobs")).scalar_one()
    assert status == "succeeded"


def test_a_passing_problem_is_tried_three_times(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = upload(client, files.text_pdf("x"))
    calls: list[str] = []

    def unavailable(_: FileStore, name: str) -> None:
        calls.append(name)
        raise StorageUnavailable

    monkeypatch.setattr(FileStore, "find", unavailable)

    work(engine, database_url, storage)

    assert len(calls) == 3
    assert state(client, document) == ("failed", "unavailable")


def test_a_bad_file_is_not_tried_again(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = upload(client, files.text_pdf("x"))
    calls: list[Path] = []

    def read(path: Path, **_: Any) -> list[Page]:
        calls.append(path)
        raise Unreadable("over_memory")

    monkeypatch.setattr(worker, "read_pdf", read)

    work(engine, database_url, storage)

    assert len(calls) == 1
    assert state(client, document) == ("failed", "over_memory")


def test_document_text_never_reaches_the_logs(
    client: TestClient,
    engine: Engine,
    database_url: str,
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    document = upload(client, files.text_pdf("x"))
    # The database refuses NUL, so saving this page really fails.
    monkeypatch.setattr(worker, "read_pdf", lambda path, **_: [Page(1, "TOPSECRET\x00", True)])
    caplog.set_level(logging.DEBUG)

    work(engine, database_url, storage)

    assert state(client, document) == ("failed", "reader_error")
    assert "reading document" in caplog.text
    assert "TOPSECRET" not in caplog.text


def test_an_interrupted_reading_is_reported_and_can_be_restarted(
    client: TestClient, engine: Engine
) -> None:
    document = upload(client, files.text_pdf("x"))
    with engine.begin() as connection:
        connection.execute(
            readings.reading_table.update().values(
                status="reading", updated_at=func.now() - text("interval '1 hour'")
            )
        )

    assert state(client, document) == ("failed", "interrupted")
    restarted = client.post(f"/documents/{document}/reading", headers=JSON)
    assert (restarted.status_code, restarted.json()["status"]) == (202, "waiting")


def test_a_pdf_uploaded_before_reading_existed(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("Old"))
    with engine.begin() as connection:
        connection.execute(delete(readings.reading_table))
        connection.execute(text("TRUNCATE procrastinate_jobs CASCADE"))

    assert state(client, document) == ("not_started", None)
    client.post(f"/documents/{document}/reading", headers=JSON)
    work(engine, database_url, storage)
    assert state(client, document) == ("done", None)


def test_what_cannot_be_started(client: TestClient) -> None:
    image = upload(client, files.image("PNG"), "image/png")

    assert client.post(f"/documents/{image}/reading", headers=JSON).status_code == 409
    assert client.post(f"/documents/{uuid.uuid4()}/reading", headers=JSON).status_code == 404
    assert client.get(f"/documents/{uuid.uuid4()}/reading").status_code == 404
    assert client.post(f"/documents/{image}/reading").status_code == 415


def test_nothing_is_kept_if_the_job_cannot_be_queued(
    client: TestClient, engine: Engine, storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: Any, **__: Any) -> None:
        raise procrastinate.exceptions.ConnectorException

    monkeypatch.setattr(jobs.queue, "configure_task", fail)

    response = client.post(
        "/documents", content=files.text_pdf("x"), headers={"content-type": "application/pdf"}
    )

    assert response.status_code == 503
    with engine.connect() as connection:
        assert (
            connection.execute(select(func.count()).select_from(document_table)).scalar_one() == 0
        )
    assert list((storage / "files").iterdir()) == []


def test_deleting_while_the_text_is_saved_does_not_clash(
    client: TestClient, engine: Engine
) -> None:
    document = uuid.UUID(upload(client, files.text_pdf("x")))
    with engine.connect() as connection:
        run = connection.execute(select(readings.reading_table.c.run_id)).scalar_one()
    errors: list[BaseException] = []

    def remove() -> None:
        try:
            records.delete_document(engine, document)
        except BaseException as error:
            errors.append(error)

    deleting = threading.Thread(target=remove)

    def after(_: Any, __: Any, statement: str, *___: Any) -> None:
        # Start the delete once the run holds its reading row, before pages are written.
        if statement.startswith("UPDATE document_reading") and deleting.ident is None:
            deleting.start()
            time.sleep(0.5)

    event.listen(engine, "after_cursor_execute", after)
    try:
        readings.ReadingRecords(engine, "test").finish(document, run, "done", [Page(1, "x", True)])
    finally:
        event.remove(engine, "after_cursor_execute", after)
        deleting.join(timeout=20)

    assert errors == []
    assert (count(engine, "readings"), count(engine, "pages")) == (0, 0)


def test_starting_again_discards_the_earlier_text(
    client: TestClient, engine: Engine, database_url: str, storage: Path
) -> None:
    document = upload(client, files.text_pdf("x"))
    work(engine, database_url, storage)
    assert count(engine, "pages") == 1

    client.post(f"/documents/{document}/reading", headers=JSON)

    assert count(engine, "pages") == 0
