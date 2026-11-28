import json
import os
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, delete, insert, make_url, select, text

from inkfield.infrastructure.database import make_engine
from inkfield.infrastructure.schemas import (
    SchemaConflict,
    SchemaNotFound,
    add_version,
    create_schema,
    get_version,
    list_schemas,
    list_versions,
    schema_table,
    version_table,
)

URL = os.environ.get("INKFIELD_TEST_DATABASE_URL")
API_ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not URL, reason="INKFIELD_TEST_DATABASE_URL is not set")

FIRST = {"format_version": 1, "fields": [{"key": "b", "type": "string"}]}
SECOND = {"format_version": 1, "fields": [{"key": "a", "type": "string"}]}


@pytest.fixture(scope="module")
def migrated() -> Iterator[Engine]:
    assert URL
    # These tests destroy data, so refuse anything that is not clearly a test database.
    assert str(make_url(URL).database).endswith("_test")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("INKFIELD_DATABASE_URL", URL)
        config = Config(API_ROOT / "alembic.ini")
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        command.upgrade(config, "head")
        command.check(config)  # The migration matches the table definitions.
    engine = make_engine(URL)
    yield engine
    engine.dispose()


@pytest.fixture
def engine(migrated: Engine) -> Engine:
    with migrated.begin() as connection:
        connection.execute(delete(version_table))
        connection.execute(delete(schema_table))
    return migrated


def test_a_new_schema_is_version_1_and_can_be_read_back(engine: Engine) -> None:
    created = create_schema(engine, "invoice", FIRST)

    assert (created.name, created.version) == ("invoice", 1)
    assert get_version(engine, "invoice") == created
    assert created.definition == FIRST
    assert created.created_at.tzinfo is not None


def test_a_new_version_leaves_the_old_one_unchanged(engine: Engine) -> None:
    create_schema(engine, "invoice", FIRST)

    assert add_version(engine, "invoice", SECOND).version == 2
    assert get_version(engine, "invoice").definition == SECOND
    assert get_version(engine, "invoice", 1).definition == FIRST
    assert [v.version for v in list_versions(engine, "invoice")] == [1, 2]


def test_schemas_are_listed_by_name_with_their_latest_version(engine: Engine) -> None:
    create_schema(engine, "purchase_order", FIRST)
    create_schema(engine, "invoice", FIRST)
    add_version(engine, "invoice", SECOND)

    listed = [(s.name, s.latest_version) for s in list_schemas(engine)]

    assert listed == [("invoice", 2), ("purchase_order", 1)]


@pytest.mark.parametrize("name", ["invoice", "purchase_order", "lab_report"])
def test_examples_survive_storage_exactly(engine: Engine, name: str) -> None:
    path = Path(__file__).parent / "examples" / f"{name}.json"
    definition = json.loads(path.read_text(encoding="utf-8"))

    create_schema(engine, name, definition)

    assert get_version(engine, name).definition == definition


def test_a_name_can_be_used_only_once(engine: Engine) -> None:
    create_schema(engine, "invoice", FIRST)

    with pytest.raises(SchemaConflict):
        create_schema(engine, "invoice", SECOND)

    assert [v.version for v in list_versions(engine, "invoice")] == [1]


def test_unknown_schemas_and_versions_are_not_found(engine: Engine) -> None:
    create_schema(engine, "invoice", FIRST)

    for call in (
        lambda: get_version(engine, "nope"),
        lambda: get_version(engine, "invoice", 2),
        lambda: list_versions(engine, "nope"),
        lambda: add_version(engine, "nope", FIRST),
    ):
        with pytest.raises(SchemaNotFound):
            call()


def test_two_saves_of_the_same_version_cannot_both_succeed(engine: Engine) -> None:
    create_schema(engine, "invoice", FIRST)
    with ThreadPoolExecutor(max_workers=1) as pool, engine.connect() as rival:
        # A rival save has written version 2 but not committed it yet.
        schema_id = rival.execute(select(schema_table.c.id)).scalar_one()
        rival.execute(
            insert(version_table).values(schema_id=schema_id, version=2, definition=FIRST)
        )

        ours = pool.submit(add_version, engine, "invoice", SECOND)
        _wait_until_blocked(engine)
        rival.commit()

        with pytest.raises(SchemaConflict):
            ours.result(timeout=10)

    assert [v.version for v in list_versions(engine, "invoice")] == [1, 2]
    assert get_version(engine, "invoice", 2).definition == FIRST


def _wait_until_blocked(engine: Engine) -> None:
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with engine.connect() as connection:
            if connection.execute(waiting).scalar_one():
                return
        time.sleep(0.05)
    pytest.fail("the second save never waited for the first")
