"""Regression tests for problems found in review."""

import asyncio
import logging
import threading
import time
from pathlib import Path
from typing import Any

import files
import httpx
import pytest

from inkfield.api import documents
from inkfield.domain.documents import Limits, Rejected, accept_upload
from inkfield.infrastructure.inspect_file import inspect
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


def test_a_file_needing_too_much_memory_is_called_damaged(tmp_path: Path) -> None:
    path = tmp_path / "file.pdf"
    path.write_bytes(files.pdf())
    limits = Limits(max_pages=3, max_pixels=1, timeout_seconds=30, max_memory_bytes=1024 * 1024)

    with pytest.raises(Rejected) as refused:
        inspect(path, "application/pdf", limits)

    assert refused.value.code == "damaged_file"


def test_only_two_files_are_checked_at_once_and_waiting_ones_hold_no_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lock = threading.Lock()
    running = peak = 0
    in_thread = 0

    def slow(*_: Any, **__: Any) -> None:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.2)
        with lock:
            running -= 1
        raise Rejected("damaged_file")

    real = accept_upload

    def counted(*args: Any) -> Any:
        nonlocal in_thread
        with lock:
            in_thread = max(in_thread, running + 1)
        return real(*args)

    monkeypatch.setattr(documents, "inspect", slow)
    monkeypatch.setattr(documents, "accept_upload", counted)
    app = create_app(Settings(database_url=URL, _env_file=None))
    app.state.store.prepare()

    async def send_five() -> list[int]:
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            replies = await asyncio.gather(
                *(
                    client.post(
                        "/documents",
                        content=files.pdf(),
                        headers={"content-type": "application/pdf"},
                    )
                    for _ in range(5)
                )
            )
        return [reply.status_code for reply in replies]

    assert asyncio.run(send_five()) == [422] * 5
    assert peak == 2
    assert in_thread <= 2
