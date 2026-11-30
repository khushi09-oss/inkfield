"""What counts as an acceptable upload."""

import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import unquote

# Accepted media types and the extension used for stored files.
EXTENSIONS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}
MAX_FILENAME = 255

_SIGNATURES = {
    b"%PDF-": "application/pdf",
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}

MESSAGES = {
    "empty_file": "The file is empty.",
    "type_mismatch": "The contents do not match the declared content type.",
    "damaged_file": "The file could not be read.",
    "password_protected": "Encrypted PDFs are not accepted.",
    "too_many_pages": "The PDF has too many pages.",
    "too_many_pixels": "The image has too many pixels.",
    "check_timed_out": "Checking the file took too long.",
    "invalid_filename": "The file name cannot be used.",
}


class Rejected(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Limits:
    max_pages: int
    max_pixels: int
    timeout_seconds: float
    max_memory_bytes: int = 1024**3  # For the process that reads the file.


@dataclass(frozen=True)
class Facts:
    """What was learned about an accepted file. An image counts as one page."""

    page_count: int
    width: int | None = None
    height: int | None = None


def detect_type(head: bytes) -> str | None:
    """The media type according to the first bytes, if it is one we accept."""
    return next((kind for start, kind in _SIGNATURES.items() if head.startswith(start)), None)


def clean_filename(header: str | None) -> str | None:
    """Decode the percent-encoded name. It is a label only and never used as a path."""
    if not header:
        return None
    try:
        if not header.isascii():
            raise Rejected("invalid_filename")
        name = unquote(header, errors="strict")
    except UnicodeDecodeError as error:
        raise Rejected("invalid_filename") from error
    if len(name) > MAX_FILENAME or any(unicodedata.category(c) in {"Cc", "Cs"} for c in name):
        raise Rejected("invalid_filename")
    return name


@dataclass(frozen=True)
class Upload:
    """A received file that has not been accepted yet."""

    temporary: Path
    media_type: str
    filename: str | None
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class NewDocument:
    id: uuid.UUID
    filename: str | None
    media_type: str
    size_bytes: int
    page_count: int
    width: int | None
    height: int | None
    sha256: str


@dataclass(frozen=True)
class Document(NewDocument):
    created_at: datetime


class Storage(Protocol):
    """What these rules need from file storage."""

    def read_head(self, temporary: Path) -> bytes: ...
    def keep(self, temporary: Path, name: str) -> None: ...
    def remove(self, name: str) -> None: ...


def stored_name(document_id: uuid.UUID, media_type: str) -> str:
    return f"{document_id}{EXTENSIONS[media_type]}"


def accept_upload(
    upload: Upload,
    storage: Storage,
    inspect: Callable[[Path, str], Facts],
    record: Callable[[NewDocument], Document],
) -> Document:
    """Check a received file, store it and record it, or leave nothing stored."""
    if upload.size_bytes == 0:
        raise Rejected("empty_file")
    if detect_type(storage.read_head(upload.temporary)) != upload.media_type:
        raise Rejected("type_mismatch")
    facts = inspect(upload.temporary, upload.media_type)

    document_id = uuid.uuid4()
    name = stored_name(document_id, upload.media_type)
    storage.keep(upload.temporary, name)
    try:
        return record(
            NewDocument(
                id=document_id,
                filename=upload.filename,
                media_type=upload.media_type,
                size_bytes=upload.size_bytes,
                sha256=upload.sha256,
                **asdict(facts),
            )
        )
    except Exception:
        storage.remove(name)
        raise


def remove_document(
    document: Document, storage: Storage, delete_record: Callable[[uuid.UUID], None]
) -> None:
    """File first: if it cannot be removed, the record stays and delete can be retried."""
    storage.remove(stored_name(document.id, document.media_type))
    delete_record(document.id)
