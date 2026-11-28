"""Upload, list and delete documents. Logs carry ids and problem codes only."""

import hashlib
import logging
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Header, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from starlette.requests import ClientDisconnect

from inkfield.api.schemas import Problem, Problems
from inkfield.domain.documents import (
    EXTENSIONS,
    MESSAGES,
    Limits,
    Rejected,
    clean_filename,
    detect_type,
)
from inkfield.infrastructure import documents as records
from inkfield.infrastructure.inspect_file import inspect
from inkfield.infrastructure.storage import FileStore, StorageUnavailable
from inkfield.settings import Settings

UPLOAD_PATH = "/documents"
_MB = 1024 * 1024

logger = logging.getLogger(__name__)


def install(app: FastAPI, settings: Settings, store: FileStore) -> None:
    """Add the routes and the way their failures are reported."""
    limits = Limits(
        max_pages=settings.max_pdf_pages,
        max_pixels=settings.max_image_megapixels * 1_000_000,
        timeout_seconds=settings.check_timeout_seconds,
    )

    @app.post(
        UPLOAD_PATH,
        status_code=status.HTTP_201_CREATED,
        tags=["documents"],
        max_body_size=settings.max_upload_mb * _MB,
        responses={413: {}, 415: {}, 422: {"model": Problems}, 503: {}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {kind: {"schema": _BINARY} for kind in EXTENSIONS},
            }
        },
    )
    async def upload(
        request: Request, x_filename: Annotated[str | None, Header()] = None
    ) -> records.Document:
        """The request body is the file itself."""
        media_type = request.headers["content-type"].split(";")[0].strip().lower()
        filename = clean_filename(x_filename)
        temporary = store.new_temp()
        try:
            size, digest = await _receive(request, temporary)
            return await run_in_threadpool(
                _check_and_save,
                request.app.state.engine,
                store,
                limits,
                temporary,
                media_type,
                filename,
                size,
                digest,
            )
        finally:
            _discard(temporary)

    @app.get(UPLOAD_PATH, tags=["documents"])
    def list_all(request: Request) -> list[records.Document]:
        # No pagination yet.
        return records.list_documents(request.app.state.engine)

    @app.get(UPLOAD_PATH + "/{document_id}", tags=["documents"], responses={404: {}})
    def one(document_id: uuid.UUID, request: Request) -> records.Document:
        return records.get_document(request.app.state.engine, document_id)

    @app.delete(
        UPLOAD_PATH + "/{document_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["documents"],
        responses={404: {}, 503: {}},
    )
    def delete(document_id: uuid.UUID, request: Request) -> None:
        engine = request.app.state.engine
        document = records.get_document(engine, document_id)
        # File first: if it cannot be removed, the record stays and delete can be retried.
        store.remove(f"{document.id}{EXTENSIONS[document.media_type]}")
        records.delete_document(engine, document.id)
        logger.info("deleted document %s", document.id)

    @app.exception_handler(Rejected)
    def refused(_: Request, error: Rejected) -> JSONResponse:
        logger.info("upload refused: %s", error.code)
        location = "x-filename" if error.code == "invalid_filename" else "file"
        problem = Problem(location=location, code=error.code, message=MESSAGES[error.code])
        return JSONResponse(Problems(problems=[problem]).model_dump(), status_code=422)

    @app.exception_handler(records.DocumentNotFound)
    def not_found(_: Request, __: records.DocumentNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.exception_handler(ClientDisconnect)
    def disconnected(_: Request, __: ClientDisconnect) -> Response:
        return Response(status_code=400)  # Nobody is left to read it.

    @app.exception_handler(StorageUnavailable)
    def unavailable(_: Request, __: StorageUnavailable) -> JSONResponse:
        logger.warning("file storage is unavailable")
        return JSONResponse({"detail": "File storage is unavailable."}, status_code=503)


_BINARY: dict[str, Any] = {"type": "string", "format": "binary"}


def _discard(temporary: Path) -> None:
    """Remove a temporary file. It is already gone if it was kept."""
    try:
        temporary.unlink(missing_ok=True)
    except OSError as error:
        logger.warning("could not remove a temporary file: %s", type(error).__name__)


async def _receive(request: Request, destination: Path) -> tuple[int, str]:
    """Write the body to a file as it arrives. The route limits its size."""
    size = 0
    digest = hashlib.sha256()
    try:
        with destination.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                digest.update(chunk)
                file.write(chunk)
    except OSError as error:
        raise StorageUnavailable from error
    return size, digest.hexdigest()


def _check_and_save(
    engine: Engine,
    store: FileStore,
    limits: Limits,
    temporary: Path,
    media_type: str,
    filename: str | None,
    size: int,
    digest: str,
) -> records.Document:
    if size == 0:
        raise Rejected("empty_file")
    try:
        with temporary.open("rb") as file:
            head = file.read(8)
    except OSError as error:  # For example, removed by antivirus.
        raise StorageUnavailable from error
    if detect_type(head) != media_type:
        raise Rejected("type_mismatch")
    facts = inspect(temporary, media_type, limits)

    document_id = uuid.uuid4()
    name = f"{document_id}{EXTENSIONS[media_type]}"
    store.keep(temporary, name)
    try:
        document = records.add_document(
            engine,
            records.NewDocument(
                id=document_id,
                filename=filename,
                media_type=media_type,
                size_bytes=size,
                page_count=facts.page_count,
                width=facts.width,
                height=facts.height,
                sha256=digest,
            ),
        )
    except Exception:
        store.remove(name)
        raise
    logger.info("stored document %s", document.id)
    return document
