from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions

from app.core.config import MEGABYTE
from tests.fakes import NOTE_TEXT, stream_object, text_pdf
from tests.scans import scanned_pdf

LETTER_WIDTH, LETTER_HEIGHT = 612, 792
LONG_SCAN_PAGES = 48
OWNER_PASSWORD = "owner-only"
UNBOUNDED_CMAP = b"begincmap 1 beginbfrange <0> <FFFFFFFF> <0041> endbfrange endcmap"
MAPPED_FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>"
PDF_HEADER = b"%PDF-1.7\n"


def blank_pages_pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=LETTER_WIDTH, height=LETTER_HEIGHT)
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def long_scan(pages: int = LONG_SCAN_PAGES) -> bytes:
    return scanned_pdf([None] * pages)


def mixed_scan(pages: Sequence[bool]) -> bytes:
    return scanned_pdf([None if scanned else NOTE_TEXT for scanned in pages])


def long_text_pdf(characters: int) -> bytes:
    return text_pdf("A " * (characters // 2))


def sized_pdf(tenths_of_a_megabyte: int) -> bytes:
    size = tenths_of_a_megabyte * MEGABYTE // 10
    return PDF_HEADER + b"0" * (size - len(PDF_HEADER))


def protected_pdf(password: str = "locked-note") -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=LETTER_WIDTH, height=LETTER_HEIGHT)
    writer.encrypt(user_password=password)
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def secured_pdf(text: str = NOTE_TEXT) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(BytesIO(text_pdf(text))))
    writer.encrypt(
        user_password="",
        owner_password=OWNER_PASSWORD,
        permissions_flag=UserAccessPermissions.PRINT,
        algorithm="AES-128",
    )
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def unmappable_pdf(text: str = NOTE_TEXT) -> bytes:
    return text_pdf(text, font=MAPPED_FONT, more=[stream_object(UNBOUNDED_CMAP)])
