from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from inkfield.api import health
from inkfield.infrastructure.database import make_engine
from inkfield.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(title="Inkfield API", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    app.include_router(health.router)
    return app
