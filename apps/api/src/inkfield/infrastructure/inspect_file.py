"""Open an untrusted file in a separate, short-lived process.

This contains crashes, and hangs through the time limit. It does NOT limit memory.
"""

import json
import logging
import os
import subprocess
import sys
import warnings
from pathlib import Path

from inkfield.domain.documents import Facts, Limits, Rejected


def child_environment() -> dict[str, str]:
    """Our environment without settings or database credentials."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("INKFIELD_", "PG"))}


def inspect(path: Path, media_type: str, limits: Limits) -> Facts:
    """Return facts about the file, or raise Rejected."""
    command = [
        sys.executable,
        "-I",
        "-m",
        "inkfield.infrastructure.inspect_file",
        media_type,
        str(path),
        str(limits.max_pages),
        str(limits.max_pixels),
    ]
    try:
        # The child's error output is discarded: it can quote the document.
        done = subprocess.run(  # noqa: S603 - fixed program, server-chosen path, no shell
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=limits.timeout_seconds,
            check=True,
            env=child_environment(),
        )
        answer = json.loads(done.stdout)
    except subprocess.TimeoutExpired as error:
        raise Rejected("check_timed_out") from error
    except (subprocess.CalledProcessError, ValueError) as error:
        raise Rejected("damaged_file") from error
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


def _main(media_type: str, path: str, max_pages: str, max_pixels: str) -> None:
    warnings.simplefilter("ignore")
    logging.disable(logging.CRITICAL)
    try:
        if media_type == "application/pdf":
            answer = _examine_pdf(path, int(max_pages))
        else:
            answer = _examine_image(path, media_type, int(max_pixels))
    except Exception:  # Hostile input can make a parser fail in any way.
        answer = {"problem": "damaged_file"}
    sys.stdout.write(json.dumps(answer))


if __name__ == "__main__":
    _main(*sys.argv[1:])
