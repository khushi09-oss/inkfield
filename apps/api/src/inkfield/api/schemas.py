import logging
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, Path, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import OperationalError

from inkfield.domain.definition import check_definition
from inkfield.domain.issues import Issue
from inkfield.domain.values import is_key
from inkfield.infrastructure import schemas as store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/schemas", tags=["schemas"], responses={503: {}})

VersionNumber = Annotated[int, Path(ge=1, le=2_147_483_647)]


class NewVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    definition: Any


class NewSchema(NewVersion):
    name: str


class Problem(BaseModel):
    location: str
    code: str
    message: str


class Problems(BaseModel):
    problems: list[Problem]


class InvalidRequest(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems


INVALID: dict[int | str, dict[str, Any]] = {422: {"model": Problems}}


@router.post("", status_code=status.HTTP_201_CREATED, responses={**INVALID, 409: {}})
def create(body: NewSchema, request: Request) -> store.SchemaVersion:
    problems = []
    if not is_key(body.name):
        problems.append(
            Problem(location="name", code="invalid_key", message="The name breaks the key rule.")
        )
    problems += _definition_problems(body.definition)
    if problems:
        raise InvalidRequest(problems)
    return store.create_schema(request.app.state.engine, body.name, body.definition)


@router.get("")
def list_all(request: Request) -> list[store.SchemaSummary]:
    # No pagination yet; add it before schemas number in the thousands.
    return store.list_schemas(request.app.state.engine)


@router.get("/{name}", responses={404: {}})
def latest(name: str, request: Request) -> store.SchemaVersion:
    return store.get_version(request.app.state.engine, _existing(name))


@router.post(
    "/{name}/versions",
    status_code=status.HTTP_201_CREATED,
    responses={**INVALID, 404: {}, 409: {}},
)
def add(name: str, body: NewVersion, request: Request) -> store.SchemaVersion:
    if problems := _definition_problems(body.definition):
        raise InvalidRequest(problems)
    return store.add_version(request.app.state.engine, _existing(name), body.definition)


@router.get("/{name}/versions", responses={404: {}})
def versions(name: str, request: Request) -> list[store.VersionInfo]:
    return store.list_versions(request.app.state.engine, _existing(name))


@router.get("/{name}/versions/{number}", responses={404: {}})
def one_version(name: str, number: VersionNumber, request: Request) -> store.SchemaVersion:
    return store.get_version(request.app.state.engine, _existing(name), number)


def _existing(name: str) -> str:
    """A name that breaks the key rule cannot exist, and may upset the database."""
    if not is_key(name):
        raise store.SchemaNotFound
    return name


def _definition_problems(definition: object) -> list[Problem]:
    return [_problem(issue) for issue in check_definition(definition)]


def _problem(issue: Issue) -> Problem:
    location = f"definition.{issue.location}" if issue.location else "definition"
    return Problem(location=location, code=issue.code, message=issue.message)


def install(app: FastAPI) -> None:
    """Add the routes and the way their failures are reported."""

    def problems_response(problems: list[Problem]) -> JSONResponse:
        return JSONResponse(Problems(problems=problems).model_dump(), status_code=422)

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

    @app.exception_handler(store.SchemaNotFound)
    def not_found(_: Request, __: store.SchemaNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.exception_handler(store.SchemaConflict)
    def conflict(_: Request, __: store.SchemaConflict) -> JSONResponse:
        detail = "The name is already used, or another save happened first. Try again."
        return JSONResponse({"detail": detail}, status_code=409)

    @app.exception_handler(OperationalError)
    def unavailable(_: Request, error: OperationalError) -> JSONResponse:
        # Log the type only: driver messages can include connection details.
        logger.warning("database request failed: %s", type(error).__name__)
        return JSONResponse({"detail": "The database is unavailable."}, status_code=503)

    app.include_router(router)
