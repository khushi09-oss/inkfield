"""Routes for the text read from a document."""

import uuid

from fastapi import APIRouter, FastAPI, HTTPException, Request, status

from inkfield.api.documents import UPLOAD_PATH
from inkfield.domain.reading import Reading, ReadLimits, describe
from inkfield.infrastructure import documents as records
from inkfield.infrastructure import readings

_PATH = UPLOAD_PATH + "/{document_id}/reading"

router = APIRouter(tags=["documents"])


def _current(request: Request, document_id: uuid.UUID) -> Reading:
    engine = request.app.state.engine
    media_type = records.get_document(engine, document_id).media_type
    stored, pages = readings.get_reading(engine, document_id)
    return describe(media_type, stored, pages, ReadLimits())


@router.get(_PATH, responses={404: {}})
def reading(document_id: uuid.UUID, request: Request) -> Reading:
    return _current(request, document_id)


@router.post(_PATH, status_code=status.HTTP_202_ACCEPTED, responses={404: {}, 409: {}})
def start(document_id: uuid.UUID, request: Request) -> Reading:
    """Read the document, or read it again. Send `Content-Type: application/json`, no body."""
    engine = request.app.state.engine
    if records.get_document(engine, document_id).media_type != "application/pdf":
        raise HTTPException(status.HTTP_409_CONFLICT, "This file type needs text recognition.")
    readings.request_reading(engine, document_id)
    return _current(request, document_id)


def install(app: FastAPI) -> None:
    app.include_router(router)
