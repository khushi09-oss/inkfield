"""Regression tests for problems found in review."""

import asyncio
import logging
from pathlib import Path
from typing import Any

import files
import pytest

from inkfield.domain.documents import Limits, Rejected
from inkfield.infrastructure.inspect_file import child_environment, inspect
from inkfield.infrastructure.storage import FileStore, StorageUnavailable
from inkfield.main import create_app
from inkfield.settings import REPOSITORY_ROOT, Settings

URL = "postgresql+psycopg://nobody:x@127.0.0.1:1/none?connect_timeout=1"


def test_an_empty_storage_setting_keeps_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKFIELD_STORAGE_DIR", "")

    settings = Settings(database_url=URL, _env_file=None)

    assert settings.storage_dir == REPOSITORY_ROOT / "var" / "documents"


def test_nothing_is_stored_if_folders_could_not_be_made_private(tmp_path: Path) -> None:
    # The folders exist, but prepare() never succeeded.
    for name in ("files", "tmp"):
        (tmp_path / name).mkdir()

    with pytest.raises(StorageUnavailable):
        FileStore(tmp_path).new_temp()


def test_an_unreadable_storage_folder_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileStore(tmp_path / "documents")
    store.prepare()

    def refuse(_: Path) -> bool:
        raise PermissionError

    monkeypatch.setattr(Path, "is_dir", refuse)

    with pytest.raises(StorageUnavailable):
        store.require()


def test_a_modern_encrypted_pdf_is_called_encrypted(tmp_path: Path) -> None:
    path = tmp_path / "upload"
    path.write_bytes(files.aes256_pdf())

    with pytest.raises(Rejected) as error:
        inspect(path, "application/pdf", Limits(max_pages=3, max_pixels=1, timeout_seconds=30))

    assert error.value.code == "password_protected"


def test_the_checking_process_is_not_given_our_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKFIELD_DATABASE_URL", URL)
    monkeypatch.setenv("PGPASSWORD", "x")

    environment = child_environment()

    assert not [name for name in environment if name.startswith(("INKFIELD_", "PG"))]


def test_application_log_lines_are_actually_written(tmp_path: Path) -> None:
    create_app(Settings(database_url=URL, storage_dir=tmp_path, _env_file=None))

    logger = logging.getLogger("inkfield.api.documents")

    assert logger.isEnabledFor(logging.INFO)
    assert logging.getLogger("inkfield").handlers


def test_a_client_that_disconnects_is_not_an_application_error(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=URL, storage_dir=tmp_path, _env_file=None))
    FileStore(tmp_path).prepare()
    scope: dict[str, Any] = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/documents",
        "raw_path": b"/documents",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"localhost"), (b"content-type", b"application/pdf")],
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 80),
    }
    incoming: list[dict[str, Any]] = [
        {"type": "http.request", "body": b"%PDF-", "more_body": True},
        {"type": "http.disconnect"},
    ]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return incoming.pop(0)

    async def send(message: Any) -> None:
        sent.append(message)

    # The app prepares storage at startup, which this bare call skips.
    app.state.store.prepare()
    asyncio.run(app(scope, receive, send))

    assert sent[0]["status"] == 400
    assert list((tmp_path / "tmp").iterdir()) == []
