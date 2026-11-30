import uuid

import pytest
from sqlalchemy import Connection, Engine, func, insert, inspect, select, text

from inkfield.infrastructure import jobs
from inkfield.infrastructure.documents import document_table


def add_row_and_job(connection: Connection) -> None:
    document_id = uuid.uuid4()
    connection.execute(
        insert(document_table).values(
            id=document_id,
            media_type="application/pdf",
            size_bytes=1,
            page_count=1,
            sha256="0" * 64,
        )
    )
    jobs.enqueue_reading(connection, document_id, uuid.uuid4())


def saved(engine: Engine) -> tuple[int, int]:
    """Rows and jobs that other connections can see."""
    with engine.connect() as connection:
        rows = connection.execute(select(func.count()).select_from(document_table)).scalar_one()
        queued = connection.execute(text("SELECT count(*) FROM procrastinate_jobs")).scalar_one()
    return rows, queued


def test_the_queue_tables_exist_after_migration(engine: Engine) -> None:
    assert "procrastinate_jobs" in inspect(engine).get_table_names()


def test_a_row_and_its_job_are_saved_together(engine: Engine) -> None:
    with engine.begin() as connection:
        add_row_and_job(connection)
        assert saved(engine) == (0, 0)  # Neither is visible before the commit.
    assert saved(engine) == (1, 1)


def test_a_row_and_its_job_are_abandoned_together(engine: Engine) -> None:
    with pytest.raises(RuntimeError), engine.begin() as connection:
        add_row_and_job(connection)
        raise RuntimeError("something failed after both were written")
    assert saved(engine) == (0, 0)


def test_a_queued_job_holds_only_ids(engine: Engine) -> None:
    with engine.begin() as connection:
        add_row_and_job(connection)
    with engine.connect() as connection:
        arguments = connection.execute(text("SELECT args FROM procrastinate_jobs")).scalar_one()
    assert sorted(arguments) == ["document_id", "run_id"]


def test_a_worker_runs_a_queued_job(engine: Engine) -> None:
    seen: list[int] = []
    app = jobs.worker_app(engine.url)

    @app.task(name="test.record")
    def record(value: int) -> None:
        seen.append(value)

    with engine.begin() as connection:
        app.configure_task("test.record", connection=connection.connection.driver_connection).defer(
            value=7
        )

    jobs.run_worker(app, wait=False)  # Stop when the queue is empty.

    assert seen == [7]
    with engine.connect() as connection:
        status = connection.execute(text("SELECT status FROM procrastinate_jobs")).scalar_one()
    assert status == "succeeded"
