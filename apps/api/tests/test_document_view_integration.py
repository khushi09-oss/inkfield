"""What the web screens need: each document's status in the list, and the original file."""

import shutil
import uuid
from pathlib import Path

import files
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_reading_integration import client, storage, upload, work  # noqa: F401


def statuses(client: TestClient) -> dict[str, str]:  # noqa: F811
    return {d["id"]: d["reading_status"] for d in client.get("/documents").json()}


def test_the_list_says_where_each_reading_stands(
    client: TestClient,  # noqa: F811
    engine: Engine,
    database_url: str,
    storage: Path,  # noqa: F811
) -> None:
    pdf = upload(client, files.text_pdf("Invoice 42"))
    photo = upload(client, files.image("PNG"), "image/png")

    assert statuses(client) == {pdf: "waiting", photo: "needs_ocr"}

    work(engine, database_url, storage)

    assert statuses(client) == {pdf: "done", photo: "needs_ocr"}


def test_the_original_pdf_comes_back_unchanged(client: TestClient) -> None:  # noqa: F811
    content = files.text_pdf("Invoice 42")
    document = upload(client, content)

    response = client.get(f"/documents/{document}/file")

    assert (response.status_code, response.content) == (200, content)
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == "inline"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    # Only our own page may frame it. A stricter policy stops the browser's PDF viewer.
    assert response.headers["content-security-policy"] == "frame-ancestors 'self'"


def test_an_image_is_sent_so_that_it_can_run_nothing(client: TestClient) -> None:  # noqa: F811
    document = upload(client, files.image("PNG"), "image/png")

    response = client.get(f"/documents/{document}/file")

    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; sandbox; frame-ancestors 'none'"
    )


def test_a_file_that_is_not_there(client: TestClient, storage: Path) -> None:  # noqa: F811
    assert client.get(f"/documents/{uuid.uuid4()}/file").status_code == 404

    document = upload(client, files.text_pdf("x"))
    (storage / "files" / f"{document}.pdf").unlink()

    assert client.get(f"/documents/{document}/file").status_code == 404


def test_unavailable_storage(client: TestClient, storage: Path) -> None:  # noqa: F811
    document = upload(client, files.text_pdf("x"))
    shutil.rmtree(storage / "files")

    assert client.get(f"/documents/{document}/file").status_code == 503
