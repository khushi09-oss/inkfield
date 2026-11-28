import logging
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from inkfield.infrastructure.database import ping

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok", "unavailable"]


@router.get("/health")
def live() -> Health:
    """The process is running."""
    return Health(status="ok")


@router.get("/health/ready", responses={503: {"model": Health}})
def ready(request: Request, response: Response) -> Health:
    """The process can reach its database."""
    try:
        ping(request.app.state.engine)
    except SQLAlchemyError as error:
        # Log the type only: driver messages can include connection details.
        logger.warning("database readiness check failed: %s", type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="unavailable")
    return Health(status="ok")
