from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader, PdfWriter

from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS, guarded_read, opened_pdf

__all__ = ["PdfPages", "page_count", "page_pdf", "pdf_pages"]


@dataclass(frozen=True)
class PdfPages:
    count: int
    without_text: tuple[int, ...]


def pdf_pages(pdf: bytes) -> PdfPages:
    texts = guarded_read(lambda: [(page.extract_text() or "").strip() for page in opened_pdf(pdf).pages])
    lacking = tuple(number for number, text in enumerate(texts, start=1) if len(text) < MIN_TEXT_LAYER_CHARS)
    return PdfPages(len(texts), lacking)


def page_count(pdf: bytes) -> int:
    return guarded_read(lambda: len(opened_pdf(pdf).pages))


def page_pdf(pdf: bytes, number: int) -> bytes:
    reader, count = guarded_read(lambda: _counted(pdf))
    if not 1 <= number <= count:
        raise ValueError(f"the PDF has no page {number}")
    return guarded_read(lambda: _single_page(reader, number))


def _counted(pdf: bytes) -> tuple[PdfReader, int]:
    reader = opened_pdf(pdf)
    return reader, len(reader.pages)


def _single_page(reader: PdfReader, number: int) -> bytes:
    writer = PdfWriter()
    writer.add_page(reader.pages[number - 1])
    written = BytesIO()
    writer.write(written)
    return written.getvalue()
