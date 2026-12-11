"""Error replies shared by all routes."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError

from inkfield.infrastructure.jobs import QueueUnavailable

logger = logging.getLogger(__name__)

MAX_PROBLEMS = 100  # A small bad request can have thousands, making a reply of several MB.


class Problem(BaseModel):
    location: str
    code: str
    message: str


class Problems(BaseModel):
    problems: list[Problem]


class InvalidRequest(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems


def problems_response(problems: list[Problem]) -> JSONResponse:
    if len(problems) > MAX_PROBLEMS:
        more = f"Only the first {MAX_PROBLEMS} problems are listed."
        cut = Problem(location="", code="too_many_problems", message=more)
        problems = [*problems[:MAX_PROBLEMS], cut]
    return JSONResponse(Problems(problems=problems).model_dump(), status_code=422)


def install(app: FastAPI) -> None:
    @app.exception_handler(InvalidRequest)
    def invalid(_: Request, error: InvalidRequest) -> JSONResponse:
        return problems_response(error.problems)

    @app.exception_handler(RequestValidationError)
    def malformed(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's default reply repeats the input, which can itself fail to encode.
        problems = []
        for item in error.errors():
            location = item["loc"][1:]
            if item["type"] == "extra_forbidden":
                location = location[:-1]  # The unknown name is the caller's text.
            problems.append(
                Problem(
                    location=".".join(str(part) for part in location),
                    code=item["type"],
                    message=item["msg"],
                )
            )
        return problems_response(problems)

    @app.exception_handler(QueueUnavailable)
    @app.exception_handler(OperationalError)
    def unavailable(_: Request, error: Exception) -> JSONResponse:
        # Log the type only: driver messages can include connection details.
        logger.warning("database request failed: %s", type(error).__name__)
        return JSONResponse({"detail": "The database is unavailable."}, status_code=503)
