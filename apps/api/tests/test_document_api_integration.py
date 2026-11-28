import hashlib
import shutil
from collections.abc import Iterator
from pathlib import Path

import files
import httpx
import pytest
from conftest import local_client
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from inkfield.main import create_app
from inkfield.settings import Settings

MB = 1024 * 1024


def make_client(url: str, storage: Path) -> TestClient:
    settings = Settings(
        database_url=url,
        storage_dir=storage,
        max_upload_mb=1,
        max_pdf_pages=3,
        max_image_megapixels=1,
        _env_file=None,
    )
    return local_client(create_app(settings))


@pytest.fixture
def storage(tmp_path: Path) -> Path:
    return tmp_path / "documents"


@pytest.fixture
def client(engine: Engine, database_url: str, storage: Path) -> Iterator[TestClient]:
    with make_client(database_url, storage) as test_client:
        yield test_client


def upload(
    client: TestClient, content: bytes, media_type: str, name: str | None = None
) -> httpx.Response:
    headers = {"content-type": media_type}
    if name is not None:
        headers["x-filename"] = name
    response: httpx.Response = client.post("/documents", content=content, headers=headers)
    return response


def stored(storage: Path) -> list[str]:
    return sorted(p.name for folder in ("files", "tmp") for p in (storage / folder).iterdir())


@pytest.mark.parametrize(
    ("content", "media_type", "extension", "size"),
    [
        (files.pdf(3), "application/pdf", ".pdf", (3, None, None)),
        (files.image("JPEG"), "image/jpeg", ".jpg", (1, 8, 4)),
        (files.image("MPO"), "image/jpeg", ".jpg", (1, 8, 4)),
        (files.image("PNG"), "image/png", ".png", (1, 8, 4)),
    ],
)
def test_each_accepted_type_is_stored_unchanged(
    client: TestClient,
    storage: Path,
    content: bytes,
    media_type: str,
    extension: str,
    size: tuple[int, int | None, int | None],
) -> None:
    response = upload(client, content, media_type)

    assert response.status_code == 201
    record = response.json()
    assert (record["page_count"], record["width"], record["height"]) == size
    assert (record["media_type"], record["size_bytes"]) == (media_type, len(content))
    assert record["sha256"] == hashlib.sha256(content).hexdigest()
    assert record["filename"] is None
    assert stored(storage) == [record["id"] + extension]
    assert (storage / "files" / (record["id"] + extension)).read_bytes() == content


def test_a_hostile_file_name_is_only_a_label(client: TestClient, storage: Path) -> None:
    record = upload(client, files.pdf(), "application/pdf", "..%2F..%2Fevil.pdf").json()

    assert record["filename"] == "../../evil.pdf"
    assert stored(storage) == [record["id"] + ".pdf"]
    assert not list(storage.parent.rglob("evil.pdf"))


@pytest.mark.parametrize(
    ("content", "media_type", "name", "code"),
    [
        (b"", "application/pdf", None, "empty_file"),
        (files.image("PNG"), "application/pdf", None, "type_mismatch"),
        (b"hello", "image/png", None, "type_mismatch"),
        (b"%PDF-1.7 s3cret-contents", "application/pdf", None, "damaged_file"),
        (files.pdf(password="x"), "application/pdf", None, "password_protected"),
        (files.pdf(4), "application/pdf", None, "too_many_pages"),
        (files.image("PNG", 1001, 1000), "image/png", None, "too_many_pixels"),
        (files.pdf(), "application/pdf", "a%00s3cret-name", "invalid_filename"),
    ],
)
def test_refused_files_leave_nothing_behind(
    client: TestClient,
    storage: Path,
    caplog: pytest.LogCaptureFixture,
    content: bytes,
    media_type: str,
    name: str | None,
    code: str,
) -> None:
    response = upload(client, content, media_type, name)

    assert response.status_code == 422
    assert [p["code"] for p in response.json()["problems"]] == [code]
    assert stored(storage) == []
    assert client.get("/documents").json() == []
    assert "s3cret" not in caplog.text + response.text


def test_the_size_limit_is_exact(client: TestClient, storage: Path) -> None:
    at_limit = files.image("PNG").ljust(MB, b"\0")

    assert upload(client, at_limit, "image/png").status_code == 201
    assert upload(client, at_limit + b"\0", "image/png").status_code == 413
    chunks = iter([at_limit, b"\0"])  # No declared length.
    response = client.post("/documents", content=chunks, headers={"content-type": "image/png"})
    assert response.status_code == 413
    assert len(stored(storage)) == 1


@pytest.mark.parametrize(
    "content_type", ["application/json", "text/plain", "multipart/form-data; boundary=x"]
)
def test_other_content_types_are_refused(client: TestClient, content_type: str) -> None:
    assert upload(client, files.pdf(), content_type).status_code == 415


def test_file_types_are_accepted_nowhere_else(client: TestClient) -> None:
    response = client.post("/schemas", content=b"x", headers={"content-type": "image/png"})

    assert response.status_code == 415


def test_other_requests_keep_the_small_limit(client: TestClient) -> None:
    body = b" " * (100 * 1024 + 1)

    response = client.post("/schemas", content=body, headers={"content-type": "application/json"})

    assert response.status_code == 413


def test_list_read_and_delete(client: TestClient, storage: Path) -> None:
    first = upload(client, files.pdf(), "application/pdf").json()
    second = upload(client, files.pdf(), "application/pdf").json()  # Same contents, new one.

    assert [d["id"] for d in client.get("/documents").json()] == [second["id"], first["id"]]
    assert client.get(f"/documents/{first['id']}").json() == first

    assert client.delete(f"/documents/{first['id']}").status_code == 204

    assert stored(storage) == [second["id"] + ".pdf"]
    assert client.get(f"/documents/{first['id']}").status_code == 404
    assert client.delete(f"/documents/{first['id']}").status_code == 404


def test_a_record_whose_file_is_missing_can_be_deleted(client: TestClient, storage: Path) -> None:
    record = upload(client, files.pdf(), "application/pdf").json()
    (storage / "files" / f"{record['id']}.pdf").unlink()

    assert client.delete(f"/documents/{record['id']}").status_code == 204
    assert client.get("/documents").json() == []


def test_nothing_is_deleted_if_the_file_cannot_be_removed(
    client: TestClient, storage: Path
) -> None:
    record = upload(client, files.pdf(), "application/pdf").json()
    path = storage / "files" / f"{record['id']}.pdf"
    path.unlink()
    path.mkdir()  # A folder cannot be removed like a file.

    assert client.delete(f"/documents/{record['id']}").status_code == 503
    assert client.get(f"/documents/{record['id']}").status_code == 200


def test_a_missing_storage_folder_is_unavailable_not_recreated(
    client: TestClient, storage: Path
) -> None:
    record = upload(client, files.pdf(), "application/pdf").json()
    shutil.rmtree(storage)

    assert upload(client, files.pdf(), "application/pdf").status_code == 503
    assert client.delete(f"/documents/{record['id']}").status_code == 503
    assert client.get(f"/documents/{record['id']}").status_code == 200
    assert not storage.exists()


def test_a_failed_save_leaves_no_file(storage: Path) -> None:
    unreachable = "postgresql+psycopg://nobody:x@127.0.0.1:1/none?connect_timeout=1"
    with make_client(unreachable, storage) as client:
        response = upload(client, files.pdf(), "application/pdf")

    assert response.status_code == 503
    assert stored(storage) == []
