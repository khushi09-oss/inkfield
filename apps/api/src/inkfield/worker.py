"""The worker: a second process that reads documents. Start it with `python -m inkfield.worker`."""

import logging
import time
import uuid
from collections.abc import Callable
from functools import partial

import procrastinate
from sqlalchemy import URL, Engine, make_url
from sqlalchemy.exc import OperationalError

from inkfield.domain.reading import ReadLimits, perform_run
from inkfield.infrastructure import jobs
from inkfield.infrastructure.database import make_engine
from inkfield.infrastructure.read_pdf import READER, read_pdf
from inkfield.infrastructure.readings import ReadingRecords
from inkfield.infrastructure.storage import FileStore, StorageUnavailable
from inkfield.logs import write_log_lines
from inkfield.settings import Settings

logger = logging.getLogger(__name__)

# Problems that may pass. Anything else fails at once.
_PASSING = (OperationalError, StorageUnavailable, OSError)
_RETRIES = 2  # Three runs in total.
RESTART_SECONDS = 5.0


class TryAgain(Exception):
    pass


class ReadingError(Exception):
    pass


def build_app(
    url: URL,
    engine: Engine,
    store: FileStore,
    limits: ReadLimits | None = None,
    retry_wait: int = 5,
) -> procrastinate.App:
    """The queue app with the reading job registered."""
    app = jobs.worker_app(url)
    records = ReadingRecords(engine, READER)
    limits = limits or ReadLimits()
    retry = procrastinate.RetryStrategy(
        max_attempts=_RETRIES,
        wait=retry_wait,
        linear_wait=retry_wait,
        retry_exceptions=[TryAgain],
    )

    @app.task(name=jobs.READ_DOCUMENT, retry=retry, pass_context=True)
    def read_document(context: procrastinate.JobContext, document_id: str, run_id: str) -> None:
        document, run = uuid.UUID(document_id), uuid.UUID(run_id)
        # The queue logs whatever is raised here, and an original message can quote the
        # document. So only the kind of error goes further.
        try:
            perform_run(document, run, records, store, partial(read_pdf, limits=limits))
        except _PASSING as error:
            kind = type(error).__name__
            logger.warning("could not read document %s yet: %s", document, kind)
            if context.job.attempts >= _RETRIES:
                _fail(records, document, run, "unavailable")
            raise TryAgain(kind) from None
        except Exception as error:
            kind = type(error).__name__
            logger.error("reading document %s failed: %s", document, kind)
            _fail(records, document, run, "reader_error")
            raise ReadingError(kind) from None

    return app


def _fail(records: ReadingRecords, document: uuid.UUID, run: uuid.UUID, reason: str) -> None:
    try:
        records.fail(document, run, reason)
    except Exception as error:  # The reading then shows as interrupted, or can be restarted.
        logger.warning("could not record a failed reading: %s", type(error).__name__)


def keep_running(run: Callable[[], None], wait: Callable[[float], None]) -> None:
    """Run until `run` returns, starting again after a failure such as a database restart."""
    while True:
        try:
            return run()
        except Exception as error:  # Only its kind: messages can include connection details.
            logger.error("worker stopped by %s; starting again", type(error).__name__)
            wait(RESTART_SECONDS)


def main() -> None:
    settings = Settings()
    write_log_lines("inkfield", "procrastinate")
    url = settings.database_url.get_secret_value()
    store = FileStore(settings.storage_dir)
    engine = make_engine(url)
    keep_running(lambda: jobs.run_worker(build_app(make_url(url), engine, store)), time.sleep)


if __name__ == "__main__":
    main()
