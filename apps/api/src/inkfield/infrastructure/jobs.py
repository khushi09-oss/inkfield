"""The job queue (Procrastinate, ADR 0008).

Jobs are created by name, so the code that creates them does not import the code that runs them.
"""

import asyncio
import logging
import sys
import uuid

import procrastinate
import procrastinate.exceptions
from sqlalchemy import URL, Connection

READ_DOCUMENT = "inkfield.read_document"

logger = logging.getLogger(__name__)

# Creating jobs on a caller's connection needs no connection settings of its own.
queue = procrastinate.App(connector=procrastinate.PsycopgConnector())


class QueueUnavailable(Exception):
    pass


def enqueue_reading(connection: Connection, document_id: uuid.UUID, run_id: uuid.UUID) -> None:
    """Add the job inside the caller's transaction: it exists only if the caller commits."""
    try:
        queue.configure_task(
            READ_DOCUMENT,
            # SQLAlchemy's underlying psycopg connection, so both writes share one transaction.
            connection=connection.connection.driver_connection,
        ).defer(document_id=str(document_id), run_id=str(run_id))
    except procrastinate.exceptions.ConnectorException as error:
        logger.warning("could not queue a job: %s", type(error).__name__)
        raise QueueUnavailable from None


def worker_app(url: URL) -> procrastinate.App:
    """An app that can run jobs, connected to the database at `url`."""
    conninfo = url.set(drivername="postgresql").render_as_string(hide_password=False)
    return procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=conninfo))


def run_worker(app: procrastinate.App, *, wait: bool = True) -> None:
    """Run jobs one at a time. With `wait=False`, stop once the queue is empty."""

    async def run() -> None:
        async with app.open_async():
            await app.run_worker_async(concurrency=1, wait=wait)

    # The database driver cannot use Windows' default event loop.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(run(), loop_factory=loop)
