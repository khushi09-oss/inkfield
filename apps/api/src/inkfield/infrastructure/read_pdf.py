"""Read the text inside a PDF, in the separate process that `child_process` provides."""

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

from inkfield.domain.reading import Page, ReadLimits, Unreadable
from inkfield.infrastructure import child_process

# Recorded with each result, so results from an older reader can be found later.
READER = f"pypdf {version('pypdf')}"

_REASONS = {
    "timed_out": "timed_out",
    "over_memory": "over_memory",
    "refused": "damaged_file",
    "crashed": "reader_crashed",
}


def read_pdf(path: Path, limits: ReadLimits) -> list[Page]:
    """Return the text of each page, or raise Unreadable."""
    program = [
        "-m",
        "inkfield.infrastructure.read_pdf",
        str(path),
        str(limits.max_characters),
    ]
    try:
        answer = child_process.run(
            program, timeout=limits.timeout_seconds, memory=limits.max_memory_bytes
        )
    except child_process.ParserFailed as error:
        raise Unreadable(_REASONS[error.reason]) from error
    if "problem" in answer:
        raise Unreadable(answer["problem"])
    return [
        Page(number=number, text=text, has_text=bool(text.strip()))
        for number, text in enumerate(answer["pages"], start=1)
    ]


def clean(text: str) -> str:
    """Remove what PostgreSQL cannot store: NUL, and halves of surrogate pairs."""
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def _main(path: str, max_characters: str) -> dict[str, Any]:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    try:
        reader = PdfReader(path)
        encrypted = reader.is_encrypted
    except DependencyError:  # AES encryption needs a library we do not install.
        encrypted = True
    if encrypted:
        return {"problem": "password_protected"}
    pages: list[str] = []
    total = 0
    for page in reader.pages:
        text = clean(page.extract_text())
        total += len(text)
        if total > int(max_characters):
            return {"problem": "too_much_text"}
        pages.append(text)
    return {"pages": pages}


if __name__ == "__main__":
    child_process.serve(lambda: _main(*sys.argv[1:]))
