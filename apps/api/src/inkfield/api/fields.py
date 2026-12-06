"""Route for the fields found in a document."""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from pydantic import BaseModel

from inkfield.api.documents import UPLOAD_PATH
from inkfield.api.errors import Problem
from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.invoice import INVOICE_DEFINITION
from inkfield.domain.reading import DONE, ReadLimits, describe
from inkfield.domain.result import check_result
from inkfield.infrastructure import documents as records
from inkfield.infrastructure import readings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])


class Fields(BaseModel):
    """`fields` has one entry per field of the definition, as `check_result` describes them."""

    definition: dict[str, Any]
    fields: dict[str, Any]
    review: list[Problem]


@router.get(UPLOAD_PATH + "/{document_id}/fields", responses={404: {}, 409: {}})
def fields(document_id: uuid.UUID, request: Request) -> Fields:
    """Fields found with simple rules, worked out from the saved text on each request."""
    engine = request.app.state.engine
    media_type = records.get_document(engine, document_id).media_type
    stored, pages = readings.get_reading(engine, document_id)
    reading = describe(media_type, stored, pages, ReadLimits())
    if reading.status != DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "The document has not been read yet.")
    result = extract_invoice(reading.pages)
    issues = check_result(INVOICE_DEFINITION, result)
    if any(issue.severity == "error" for issue in issues):  # A fault in our rules, not the file.
        logger.error("the invoice rules made an invalid result: %s", [i.code for i in issues])
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The fields could not be read.")
    review = [Problem(location=i.location, code=i.code, message=i.message) for i in issues]
    return Fields(definition=INVOICE_DEFINITION, fields=result, review=review)


def install(app: FastAPI) -> None:
    app.include_router(router)
