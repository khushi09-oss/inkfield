"""Check an untrusted file in the separate process that `child_process` provides."""

import sys
import threading
from pathlib import Path
from typing import Any

from inkfield.domain.documents import Facts, Limits, Rejected
from inkfield.infrastructure import child_process

# The memory limit is per process, so the number of processes is limited too.
_CHECKS = threading.BoundedSemaphore(2)


def inspect(path: Path, media_type: str, limits: Limits) -> Facts:
    """Return facts about the file, or raise Rejected."""
    program = [
        "-m",
        "inkfield.infrastructure.inspect_file",
        media_type,
        str(path),
        str(limits.max_pages),
        str(limits.max_pixels),
    ]
    try:
        with _CHECKS:
            answer = child_process.run(
                program, timeout=limits.timeout_seconds, memory=limits.max_memory_bytes
            )
    except child_process.ParserFailed as error:
        code = "check_timed_out" if error.reason == "timed_out" else "damaged_file"
        raise Rejected(code) from error
    if "problem" in answer:
        raise Rejected(answer["problem"])
    return Facts(**answer)


def _examine_pdf(path: str, max_pages: int) -> dict[str, object]:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    try:
        reader = PdfReader(path)
        encrypted = reader.is_encrypted
    except DependencyError:  # AES encryption needs a library we do not install.
        encrypted = True
    if encrypted:
        return {"problem": "password_protected"}
    pages = len(reader.pages)  # Walks the page tree rather than trusting its stated count.
    if pages < 1:
        return {"problem": "damaged_file"}
    if pages > max_pages:
        return {"problem": "too_many_pages"}
    return {"page_count": pages}


def _examine_image(path: str, media_type: str, max_pixels: int) -> dict[str, object]:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = max_pixels
    # Many phones write multi-picture JPEGs, which the library calls MPO.
    expected = {"image/jpeg": {"JPEG", "MPO"}, "image/png": {"PNG"}}[media_type]
    try:
        with Image.open(path, formats=["JPEG", "PNG"]) as picture:  # Header only.
            width, height = picture.size
            actual = picture.format
    except Image.DecompressionBombError:
        return {"problem": "too_many_pixels"}
    if actual not in expected or width < 1 or height < 1:
        return {"problem": "damaged_file"}
    if width * height > max_pixels:
        return {"problem": "too_many_pixels"}
    return {"page_count": 1, "width": width, "height": height}


def _main(media_type: str, path: str, max_pages: str, max_pixels: str) -> dict[str, Any]:
    if media_type == "application/pdf":
        return _examine_pdf(path, int(max_pages))
    return _examine_image(path, media_type, int(max_pixels))


if __name__ == "__main__":
    child_process.serve(lambda: _main(*sys.argv[1:]))
