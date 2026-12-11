"""Upload, list and delete documents. Logs carry ids and problem codes only."""

import asyncio
import hashlib
import logging
import uuid
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Header, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import Engine
from starlette.requests import ClientDisconnect

from inkfield.api.errors import Problem, Problems, problems_response
from inkfield.domain.documents import (
    EXTENSIONS,
    MESSAGES,
    Document,
    Limits,
    Rejected,
    Upload,
    accept_upload,
    clean_filename,
    remove_document,
    stored_name,
)
from inkfield.domain.invoice_fields import Summary, current_fields, summarise
from inkfield.domain.reading import DONE, ReadLimits, Stored, describe
from inkfield.infrastructure import ai_fields, corrections, readings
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

    # Each check may use its full memory limit, so only two run at once. Waiting happens
    # here, without holding a thread that other requests need.
    checks = asyncio.Semaphore(2)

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
    ) -> Document:
        """The request body is the file itself."""
        media_type = request.headers["content-type"].split(";")[0].strip().lower()
        filename = clean_filename(x_filename)
        temporary = store.new_temp()
        try:
            size, digest = await _receive(request, temporary)
            async with checks:
                document = await run_in_threadpool(
                    accept_upload,
                    Upload(temporary, media_type, filename, size, digest),
                    store,
                    partial(inspect, limits=limits),
                    partial(readings.add_document_and_queue, request.app.state.engine),
                )
            logger.info("stored document %s", document.id)
            return document
        finally:
            _discard(temporary)

    @app.get(UPLOAD_PATH, tags=["documents"])
    def list_all(request: Request) -> list[ListedDocument]:
        # No pagination yet.
        engine = request.app.state.engine
        documents = records.list_documents(engine)
        stored = readings.all_stored(engine)
        listed = [_listed(document, stored.get(document.id)) for document in documents]
        return _summarised(engine, listed)

    @app.get(UPLOAD_PATH + "/{document_id}", tags=["documents"], responses={404: {}})
    def one(document_id: uuid.UUID, request: Request) -> Document:
        return records.get_document(request.app.state.engine, document_id)

    @app.get(
        UPLOAD_PATH + "/{document_id}/file",
        tags=["documents"],
        response_class=FileResponse,
        responses={404: {}, 503: {}},
    )
    def original(document_id: uuid.UUID, request: Request) -> FileResponse:
        """The uploaded file, unchanged. It is untrusted: see the headers."""
        document = records.get_document(request.app.state.engine, document_id)
        path = store.find(stored_name(document.id, document.media_type))
        if path is None:
            raise records.DocumentNotFound
        return FileResponse(path, media_type=document.media_type, headers=_headers(document))

    @app.delete(
        UPLOAD_PATH + "/{document_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["documents"],
        responses={404: {}, 503: {}},
    )
    def delete(document_id: uuid.UUID, request: Request) -> None:
        engine = request.app.state.engine
        document = records.get_document(engine, document_id)
        remove_document(document, store, partial(records.delete_document, engine))
        logger.info("deleted document %s", document.id)

    @app.exception_handler(Rejected)
    def refused(_: Request, error: Rejected) -> JSONResponse:
        logger.info("upload refused: %s", error.code)
        location = "x-filename" if error.code == "invalid_filename" else "file"
        problem = Problem(location=location, code=error.code, message=MESSAGES[error.code])
        return problems_response([problem])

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


@dataclass(frozen=True)
class ListedDocument(Document):
    reading_status: str
    summary: Summary | None = None  # Only once the document has been read.


def _listed(document: Document, stored: Stored | None) -> ListedDocument:
    status = describe(document.media_type, stored, [], ReadLimits()).status
    return ListedDocument(**asdict(document), reading_status=status)


def _summarised(engine: Engine, listed: list[ListedDocument]) -> list[ListedDocument]:
    # ponytail: the rules run over every read document on each request. Store the
    # summary when it is saved if a long list ever gets slow.
    read = [document.id for document in listed if document.reading_status == DONE]
    pages = readings.pages_of(engine, read)
    from_ai = ai_fields.get_many(engine, read)
    fixed = corrections.get_many(engine, read)

    def with_summary(document: ListedDocument) -> ListedDocument:
        if document.id not in pages:
            return document
        fields = current_fields(
            pages[document.id], from_ai.get(document.id), fixed.get(document.id, {})
        )
        return replace(document, summary=summarise(fields))

    return [with_summary(document) for document in listed]


def _headers(document: Document) -> dict[str, str]:
    """Keep the browser to the type we checked, and keep other sites out."""
    # A stricter policy stops the browser's own PDF viewer from showing the file.
    policy = "frame-ancestors 'self'"
    if document.media_type != "application/pdf":
        policy = "default-src 'none'; sandbox; frame-ancestors 'none'"
    return {
        "Content-Disposition": "inline",
        "Content-Security-Policy": policy,
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Cache-Control": "no-store",
    }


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
