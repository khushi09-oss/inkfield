"""Reading the text of a document: what the statuses mean and how one run goes."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from inkfield.domain.documents import stored_name

# What a person is told. `failed` always comes with a reason.
NOT_STARTED = "not_started"
WAITING = "waiting"
READING = "reading"
DONE = "done"
NEEDS_OCR = "needs_ocr"
FAILED = "failed"

# A run marked as reading for longer than the time limit plus this has been interrupted.
INTERRUPTED_MARGIN_SECONDS = 60


@dataclass(frozen=True)
class ReadLimits:
    max_characters: int = 5_000_000
    timeout_seconds: float = 60
    max_memory_bytes: int = 1024**3


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    has_text: bool


@dataclass(frozen=True)
class Stored:
    """The state of a reading as recorded, and how long ago it last changed."""

    status: str
    reason: str | None
    seconds_since_change: float


@dataclass(frozen=True)
class Reading:
    status: str
    reason: str | None
    pages: list[Page]


class Unreadable(Exception):
    """The file cannot be read. Trying again would give the same answer."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def describe(
    media_type: str, stored: Stored | None, pages: list[Page], limits: ReadLimits
) -> Reading:
    """What to report about a document's reading."""
    if media_type != "application/pdf":
        return Reading(NEEDS_OCR, None, [])
    if stored is None:
        return Reading(NOT_STARTED, None, [])
    allowed = limits.timeout_seconds + INTERRUPTED_MARGIN_SECONDS
    if stored.status == READING and stored.seconds_since_change > allowed:
        return Reading(FAILED, "interrupted", [])
    return Reading(stored.status, stored.reason, pages if stored.status == DONE else [])


class Records(Protocol):
    """What a run needs from the database. Each change applies only to the current run."""

    def start(self, document_id: uuid.UUID, run_id: uuid.UUID) -> str | None:
        """Mark the run as reading and return the media type; None if it is not current."""

    def finish(
        self, document_id: uuid.UUID, run_id: uuid.UUID, status: str, pages: list[Page]
    ) -> None: ...

    def fail(self, document_id: uuid.UUID, run_id: uuid.UUID, reason: str) -> None: ...


class Files(Protocol):
    def find(self, name: str) -> Path | None: ...


def perform_run(
    document_id: uuid.UUID,
    run_id: uuid.UUID,
    records: Records,
    files: Files,
    read: Callable[[Path], list[Page]],
) -> None:
    """Read one document. A run that was replaced, or whose document is gone, does nothing.

    Failures that may pass (database or storage unavailable) are raised for the caller to retry.
    """
    media_type = records.start(document_id, run_id)
    if media_type is None:
        return
    path = files.find(stored_name(document_id, media_type))
    if path is None:
        records.fail(document_id, run_id, "file_missing")
        return
    try:
        pages = read(path)
    except Unreadable as error:
        records.fail(document_id, run_id, error.reason)
        return
    status = DONE if any(page.has_text for page in pages) else NEEDS_OCR
    records.finish(document_id, run_id, status, pages)
