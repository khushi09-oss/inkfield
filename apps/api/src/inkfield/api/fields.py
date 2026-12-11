"""Routes for the fields found in a document."""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict

from inkfield.api.documents import UPLOAD_PATH
from inkfield.api.errors import InvalidRequest, Problem
from inkfield.domain.ai_fields import FieldFinder, FinderError, accept, build_prompt, keys_to_ask
from inkfield.domain.corrections import (
    check_correction,
    clean_value,
    corrected_entry,
    editable_field,
)
from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.invoice import INVOICE_DEFINITION
from inkfield.domain.reading import DONE, Page, ReadLimits, describe
from inkfield.domain.result import check_result
from inkfield.infrastructure import ai_fields, corrections, readings
from inkfield.infrastructure import documents as records

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])
FIELDS_PATH = UPLOAD_PATH + "/{document_id}/fields"


class Ai(BaseModel):
    available: bool  # Gemini is switched on and has a key.
    ran: bool  # Gemini has already been asked about this document.


class Fields(BaseModel):
    """`fields` has one entry per field of the definition, as `check_result` describes them."""

    definition: dict[str, Any]
    fields: dict[str, Any]
    review: list[Problem]
    ai: Ai


def _pages(request: Request, document_id: uuid.UUID) -> list[Page]:
    engine = request.app.state.engine
    media_type = records.get_document(engine, document_id).media_type
    stored, pages = readings.get_reading(engine, document_id)
    reading = describe(media_type, stored, pages, ReadLimits())
    if reading.status != DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "The document has not been read yet.")
    return list(reading.pages)


def _found(pages: list[Page], saved: dict[str, Any] | None) -> dict[str, Any]:
    """Rules first; what Gemini found fills only the fields the rules did not settle."""
    result = extract_invoice(pages)
    for key, entry in (saved or {}).items():
        if key in result and result[key].get("status") != "found":
            result[key] = entry
    return result


def _answer(
    request: Request,
    document_id: uuid.UUID,
    pages: list[Page],
    saved: dict[str, Any] | None,
) -> Fields:
    """What was found, with a person's corrections on top."""
    result = _found(pages, saved)
    for key, value in corrections.get(request.app.state.engine, document_id).items():
        if key in result:
            result[key] = corrected_entry(value)
    issues = check_result(INVOICE_DEFINITION, result)
    if any(issue.severity == "error" for issue in issues):  # A fault in our code, not the file.
        logger.error("the invoice fields made an invalid result: %s", [i.code for i in issues])
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The fields could not be read.")
    review = [Problem(location=i.location, code=i.code, message=i.message) for i in issues]
    ai = Ai(available=request.app.state.field_finder is not None, ran=saved is not None)
    return Fields(definition=INVOICE_DEFINITION, fields=result, review=review, ai=ai)


@router.get(FIELDS_PATH, responses={404: {}, 409: {}})
def fields(document_id: uuid.UUID, request: Request) -> Fields:
    """Fields found with simple rules, plus any Gemini was asked for, built on each request."""
    pages = _pages(request, document_id)
    saved = ai_fields.get(request.app.state.engine, document_id)
    return _answer(request, document_id, pages, saved)


@router.post(FIELDS_PATH + "/ai", responses={404: {}, 409: {}, 502: {}, 503: {}})
def ask_ai(document_id: uuid.UUID, request: Request) -> Fields:
    """Ask Gemini for the fields the rules did not settle. Sends this document's text to Google."""
    finder: FieldFinder | None = request.app.state.field_finder
    engine = request.app.state.engine
    run_id = readings.current_run(engine, document_id)  # Before the text, so a re-read shows.
    pages = _pages(request, document_id)
    if finder is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Gemini is not switched on.")
    keys = keys_to_ask(extract_invoice(pages))
    try:
        answer = finder.find(build_prompt(INVOICE_DEFINITION, pages, keys))
    except FinderError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error)) from None
    accepted = accept(INVOICE_DEFINITION, answer, keys)
    model = request.app.state.field_model
    if not readings.save_ai_fields(engine, document_id, run_id, accepted, model):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The document was read again while Gemini was working. Ask again.",
        )
    return _answer(request, document_id, pages, accepted)


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | None  # Empty or null: it is not on the document.


def _editable(key: str) -> dict[str, Any]:
    spec = editable_field(INVOICE_DEFINITION, key)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This field cannot be corrected.")
    return spec


@router.put(FIELDS_PATH + "/{key}", responses={404: {}, 409: {}, 422: {}})
def correct(document_id: uuid.UUID, key: str, body: Correction, request: Request) -> Fields:
    """Save a person's value for one field."""
    engine = request.app.state.engine
    pages = _pages(request, document_id)
    value = clean_value(body.value)
    if issues := check_correction(_editable(key), value):
        raise InvalidRequest(
            [Problem(location=i.location, code=i.code, message=i.message) for i in issues]
        )
    saved = ai_fields.get(engine, document_id)
    corrections.save(engine, document_id, key, value, _found(pages, saved)[key])
    return _answer(request, document_id, pages, saved)


@router.delete(FIELDS_PATH + "/{key}", responses={404: {}, 409: {}})
def undo(document_id: uuid.UUID, key: str, request: Request) -> Fields:
    """Drop a correction, showing what was found again."""
    engine = request.app.state.engine
    pages = _pages(request, document_id)
    _editable(key)
    corrections.remove(engine, document_id, key)
    return _answer(request, document_id, pages, ai_fields.get(engine, document_id))


def install(app: FastAPI) -> None:
    app.include_router(router)
