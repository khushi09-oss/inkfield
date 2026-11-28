"""Small made-up files for tests. No real documents."""

import io

from PIL import Image
from pypdf import PdfWriter


def pdf(pages: int = 1, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password is not None:
        writer.encrypt(user_password=password, owner_password="owner")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def image(format_: str, width: int = 8, height: int = 4) -> bytes:
    buffer = io.BytesIO()
    first = Image.new("RGB", (width, height), "white")
    if format_ == "MPO":
        second = Image.new("RGB", (width, height), "black")
        first.save(buffer, format="MPO", save_all=True, append_images=[second])
    else:
        first.save(buffer, format=format_)
    return buffer.getvalue()
