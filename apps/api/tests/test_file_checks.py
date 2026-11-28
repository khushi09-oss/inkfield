from pathlib import Path

import files
import pytest
from pydantic import ValidationError

from inkfield.domain.documents import Facts, Limits, Rejected, clean_filename, detect_type
from inkfield.infrastructure.inspect_file import inspect
from inkfield.settings import REPOSITORY_ROOT, Settings

LIMITS = Limits(max_pages=3, max_pixels=32, timeout_seconds=30)
URL = "postgresql+psycopg://u:p@h/db"


def run(tmp_path: Path, content: bytes, media_type: str, limits: Limits = LIMITS) -> Facts:
    path = tmp_path / "upload"
    path.write_bytes(content)
    return inspect(path, media_type, limits)


def refused(tmp_path: Path, content: bytes, media_type: str, limits: Limits = LIMITS) -> str:
    with pytest.raises(Rejected) as error:
        run(tmp_path, content, media_type, limits)
    return error.value.code


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (files.pdf(), "application/pdf"),
        (files.image("JPEG"), "image/jpeg"),
        (files.image("MPO"), "image/jpeg"),
        (files.image("PNG"), "image/png"),
        (files.image("GIF"), None),
        (b" %PDF-1.7", None),
        (b"", None),
    ],
)
def test_type_comes_from_the_first_bytes(content: bytes, expected: str | None) -> None:
    assert detect_type(content[:8]) == expected


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("", None),
        ("invoice.pdf", "invoice.pdf"),
        ("%E0%A4%9A%E0%A4%BE%E0%A4%B2%E0%A4%BE%E0%A4%A8.pdf", "चालान.pdf"),
        ("..%2F..%2Fetc%2Fpasswd", "../../etc/passwd"),  # Only a label, never a path.
        ("a" * 255, "a" * 255),
    ],
)
def test_file_names_are_labels(header: str | None, expected: str | None) -> None:
    assert clean_filename(header) == expected


@pytest.mark.parametrize("header", ["a" * 256, "a%00b", "a%0Ab", "%FF", "चालान.pdf"])
def test_unusable_file_names_are_refused(header: str) -> None:
    with pytest.raises(Rejected) as error:
        clean_filename(header)

    assert error.value.code == "invalid_filename"


def test_a_pdf_at_the_page_limit_is_accepted(tmp_path: Path) -> None:
    assert run(tmp_path, files.pdf(3), "application/pdf") == Facts(page_count=3)


@pytest.mark.parametrize("format_", ["JPEG", "MPO", "PNG"])
def test_an_image_at_the_pixel_limit_is_accepted(tmp_path: Path, format_: str) -> None:
    media_type = "image/png" if format_ == "PNG" else "image/jpeg"

    facts = run(tmp_path, files.image(format_, 8, 4), media_type)

    assert facts == Facts(page_count=1, width=8, height=4)


@pytest.mark.parametrize(
    ("content", "media_type", "code"),
    [
        (files.pdf(4), "application/pdf", "too_many_pages"),
        (files.pdf(0), "application/pdf", "damaged_file"),
        (files.pdf(password="x"), "application/pdf", "password_protected"),
        (files.pdf(password=""), "application/pdf", "password_protected"),
        (b"%PDF-1.7 nonsense", "application/pdf", "damaged_file"),
        (files.image("PNG", 11, 3), "image/png", "too_many_pixels"),
        (files.image("PNG", 20, 20), "image/png", "too_many_pixels"),
        (files.image("PNG")[:20], "image/png", "damaged_file"),
        (files.image("JPEG")[:4], "image/jpeg", "damaged_file"),
    ],
)
def test_bad_files_are_refused(tmp_path: Path, content: bytes, media_type: str, code: str) -> None:
    assert refused(tmp_path, content, media_type) == code


def test_a_check_that_takes_too_long_is_stopped(tmp_path: Path) -> None:
    limits = Limits(max_pages=3, max_pixels=32, timeout_seconds=0.001)

    assert refused(tmp_path, files.pdf(), "application/pdf", limits) == "check_timed_out"


def test_limits_have_the_approved_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INKFIELD_STORAGE_DIR")
    settings = Settings(database_url=URL, _env_file=None)

    assert (settings.max_upload_mb, settings.max_pdf_pages) == (25, 50)
    assert (settings.max_image_megapixels, settings.check_timeout_seconds) == (50, 10)
    assert settings.storage_dir == REPOSITORY_ROOT / "var" / "documents"


def test_limits_can_be_changed_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKFIELD_MAX_PDF_PAGES", "200")
    monkeypatch.setenv("INKFIELD_STORAGE_DIR", "var/other")

    settings = Settings(database_url=URL, _env_file=None)

    assert settings.max_pdf_pages == 200
    assert settings.storage_dir == REPOSITORY_ROOT / "var" / "other"


@pytest.mark.parametrize(
    "name", ["max_upload_mb", "max_pdf_pages", "max_image_megapixels", "check_timeout_seconds"]
)
def test_limits_must_be_positive(name: str) -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"database_url": URL, name: 0})
