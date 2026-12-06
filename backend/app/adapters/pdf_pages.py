from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError

from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS, DocumentUnreadable, opened_pdf

__all__ = ["PdfPages", "page_count", "page_pdf", "pdf_pages"]

UNREADABLE = "the file is not a readable PDF"
BROKEN_PAGE = (PyPdfError, KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError)


@dataclass(frozen=True)
class PdfPages:
    count: int
    without_text: tuple[int, ...]


def pdf_pages(pdf: bytes) -> PdfPages:
    try:
        reader = opened_pdf(pdf)
        texts = [(page.extract_text() or "").strip() for page in reader.pages]
    except BROKEN_PAGE as error:
        raise DocumentUnreadable(UNREADABLE) from error
    lacking = tuple(number for number, text in enumerate(texts, start=1) if len(text) < MIN_TEXT_LAYER_CHARS)
    return PdfPages(len(texts), lacking)


def page_count(pdf: bytes) -> int:
    try:
        return len(opened_pdf(pdf).pages)
    except BROKEN_PAGE as error:
        raise DocumentUnreadable(UNREADABLE) from error


def page_pdf(pdf: bytes, number: int) -> bytes:
    try:
        reader = opened_pdf(pdf)
        count = len(reader.pages)
    except BROKEN_PAGE as error:
        raise DocumentUnreadable(UNREADABLE) from error
    if not 1 <= number <= count:
        raise ValueError(f"the PDF has no page {number}")
    try:
        return _single_page(reader, number)
    except BROKEN_PAGE as error:
        raise DocumentUnreadable(UNREADABLE) from error


def _single_page(reader: PdfReader, number: int) -> bytes:
    writer = PdfWriter()
    writer.add_page(reader.pages[number - 1])
    written = BytesIO()
    writer.write(written)
    return written.getvalue()
