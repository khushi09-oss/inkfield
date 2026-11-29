import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from inkfield.api import documents, errors, health, schemas
from inkfield.api.local import LOCAL_HOSTS, LocalOnly
from inkfield.infrastructure.database import make_engine
from inkfield.infrastructure.storage import FileStore
from inkfield.settings import Settings

MAX_REQUEST_BYTES = 100 * 1024  # Uploads have their own, larger limit.

logger = logging.getLogger(__name__)


def _write_our_log_lines() -> None:
    """Uvicorn configures only its own loggers."""
    package = logging.getLogger("inkfield")
    package.setLevel(logging.INFO)
    if not package.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s: %(name)s: %(message)s"))
        package.addHandler(handler)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    _write_our_log_lines()
    engine = make_engine(settings.database_url.get_secret_value())
    store = FileStore(settings.storage_dir)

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
    app.include_router(health.router)
    errors.install(app)
    schemas.install(app)
    documents.install(app, settings, store)
    return app
