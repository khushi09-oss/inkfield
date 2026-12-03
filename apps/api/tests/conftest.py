import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, make_url, text

from inkfield.infrastructure.database import make_engine
from inkfield.infrastructure.documents import document_table
from inkfield.infrastructure.schemas import schema_table, version_table

API_ROOT = Path(__file__).resolve().parents[1]


def local_client(app: FastAPI) -> TestClient:
    """A client that looks like a program on this computer."""
    return TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000))


@pytest.fixture(autouse=True)
def throwaway_storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test may write into the real storage folder."""
    monkeypatch.setenv("INKFIELD_STORAGE_DIR", str(tmp_path / "default-storage"))


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("INKFIELD_TEST_DATABASE_URL")
    if not url:
        pytest.skip("INKFIELD_TEST_DATABASE_URL is not set")
    # These tests destroy data, so refuse anything that is not clearly a test database.
    assert str(make_url(url).database).endswith("_test")
    return url


@pytest.fixture(scope="session")
def migrated(database_url: str) -> Iterator[Engine]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("INKFIELD_DATABASE_URL", database_url)
        config = Config(API_ROOT / "alembic.ini")
        engine = make_engine(database_url)
        # The queue's migrations cannot be undone, so start from an empty schema.
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
        command.upgrade(config, "heads")
        command.check(config)  # The migrations match the table definitions.
    yield engine
    engine.dispose()


@pytest.fixture
def engine(migrated: Engine) -> Engine:
    """The test database with empty tables."""
    with migrated.begin() as connection:
        connection.execute(delete(version_table))
        connection.execute(delete(schema_table))
        connection.execute(delete(document_table))
        connection.execute(text("TRUNCATE procrastinate_jobs CASCADE"))
    return migrated
