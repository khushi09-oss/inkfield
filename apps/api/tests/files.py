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


def text_pdf(*pages: str) -> bytes:
    """A digital PDF with one line of plain ASCII text per page; "" gives a page without text."""
    kids = b" ".join(b"%d 0 R" % (4 + 2 * index) for index in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(pages),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, line in enumerate(pages):
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200]"
            b" /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (5 + 2 * index)
        )
        stream = b"BT /F1 12 Tf 10 100 Td (%s) Tj ET" % line.encode("ascii") if line else b""
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    body = b"%PDF-1.7\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + content + b"\nendobj\n"
    table = len(body)
    size = len(objects) + 1
    body += b"xref\n0 %d\n0000000000 65535 f \n" % size
    body += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    body += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % size
    return body + b"startxref\n%d\n%%%%EOF\n" % table


def image(format_: str, width: int = 8, height: int = 4) -> bytes:
    buffer = io.BytesIO()
    first = Image.new("RGB", (width, height), "white")
    if format_ == "MPO":
        second = Image.new("RGB", (width, height), "black")
        first.save(buffer, format="MPO", save_all=True, append_images=[second])
    else:
        first.save(buffer, format=format_)
    return buffer.getvalue()


def aes256_pdf() -> bytes:
    """A minimal file declaring modern (AES-256) encryption. Its keys are dummies."""
    key48 = b"<" + b"00" * 48 + b">"
    key32 = b"<" + b"00" * 32 + b">"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
        b"<< /Filter /Standard /V 5 /R 6 /Length 256 /P -4"
        b" /CF << /StdCF << /CFM /AESV3 /Length 32 >> >> /StmF /StdCF /StrF /StdCF"
        b" /O "
        + key48
        + b" /U "
        + key48
        + b" /OE "
        + key32
        + b" /UE "
        + key32
        + b" /Perms <"
        + b"00" * 16
        + b"> >>",
    ]
    body = b"%PDF-1.7\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + content + b"\nendobj\n"
    table = len(body)
    body += b"xref\n0 4\n0000000000 65535 f \n"
    body += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    body += b"trailer\n<< /Size 4 /Root 1 0 R /Encrypt 3 0 R /ID [<00><00>] >>\n"
    return body + b"startxref\n%d\n%%%%EOF\n" % table
