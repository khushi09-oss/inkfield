"""What counts as an acceptable upload."""

import unicodedata
from dataclasses import dataclass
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
