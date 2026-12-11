import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from inkfield.api import documents, errors, fields, health, readings, schemas
from inkfield.api.local import LOCAL_HOSTS, LocalOnly
from inkfield.domain.ai_fields import FieldFinder
from inkfield.infrastructure.database import make_engine
from inkfield.infrastructure.gemini import Gemini
from inkfield.infrastructure.storage import FileStore
from inkfield.logs import write_log_lines
from inkfield.settings import Settings

MAX_REQUEST_BYTES = 100 * 1024  # Uploads have their own, larger limit.

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, finder: FieldFinder | None = None) -> FastAPI:
    """`finder` replaces Gemini, for tests."""
    settings = settings or Settings()
    write_log_lines("inkfield")
    engine = make_engine(settings.database_url.get_secret_value())
    store = FileStore(settings.storage_dir)
    if finder is None and settings.gemini_enabled:
        if settings.gemini_api_key is None:
            logger.warning("Gemini is switched on but there is no key, so it stays off")
        else:
            finder = Gemini(
                settings.gemini_api_key.get_secret_value(),
                settings.gemini_model,
                settings.gemini_timeout_seconds,
            )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            store.prepare()
        except OSError as error:  # Uploads will answer 503.
            logger.error("cannot prepare file storage: %s", type(error).__name__)
        yield
        engine.dispose()

    app = FastAPI(
        title="Inkfield API",
        version="0.1.0",
        lifespan=lifespan,
        max_body_size=MAX_REQUEST_BYTES,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.add_middleware(LocalOnly)  # Added last, so it runs first.
    app.state.engine = engine
    app.state.store = store
    app.state.field_finder = finder
    app.state.field_model = settings.gemini_model
    app.include_router(health.router)
    errors.install(app)
    schemas.install(app)
    documents.install(app, settings, store)
    readings.install(app)
    fields.install(app)
    return app
