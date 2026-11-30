"""Reading the text already inside a digital PDF."""

from pathlib import Path

import files
import pytest

from inkfield.domain.reading import Page, ReadLimits, Unreadable
from inkfield.infrastructure.read_pdf import clean, read_pdf


def read(tmp_path: Path, content: bytes, limits: ReadLimits | None = None) -> list[Page]:
    path = tmp_path / "file.pdf"
    path.write_bytes(content)
    return read_pdf(path, limits or ReadLimits())


def reason(tmp_path: Path, content: bytes, limits: ReadLimits | None = None) -> str:
    with pytest.raises(Unreadable) as caught:
        read(tmp_path, content, limits)
    return caught.value.reason


def test_text_is_read_page_by_page(tmp_path: Path) -> None:
    pages = read(tmp_path, files.text_pdf("Invoice 42", "", "Total 99.50"))

    assert [(p.number, p.text.strip(), p.has_text) for p in pages] == [
        (1, "Invoice 42", True),
        (2, "", False),
        (3, "Total 99.50", True),
    ]


def test_a_damaged_file(tmp_path: Path) -> None:
    assert reason(tmp_path, b"%PDF-1.7\nnot really") == "damaged_file"


def test_a_locked_file(tmp_path: Path) -> None:
    assert reason(tmp_path, files.pdf(password="x")) == "password_protected"


def test_more_text_than_allowed(tmp_path: Path) -> None:
    limits = ReadLimits(max_characters=10)

    assert reason(tmp_path, files.text_pdf("a" * 8, "b" * 8), limits) == "too_much_text"


def test_too_much_memory(tmp_path: Path) -> None:
    limits = ReadLimits(max_memory_bytes=1024 * 1024)

    assert reason(tmp_path, files.text_pdf("x"), limits) in {"over_memory", "reader_crashed"}


def test_characters_the_database_cannot_store_are_removed() -> None:
    assert clean("a\x00b\ud800c") == "ab?c"
