from __future__ import annotations

import logging
from dataclasses import dataclass
from io import BytesIO

from pypdf import PageObject, PdfReader, PdfWriter

from app.adapters.pdf_text import BROKEN_PDF, MIN_TEXT_LAYER_CHARS, guarded_read, opened_pdf
from app.ai.contracts import PdfLayer

__all__ = ["PdfPages", "page_count", "page_pdf", "pdf_layer", "pdf_pages"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfPages:
    count: int
    without_text: tuple[int, ...]


def pdf_pages(pdf: bytes) -> PdfPages:
    texts = guarded_read(lambda: [(page.extract_text() or "").strip() for page in opened_pdf(pdf).pages])
    lacking = tuple(number for number, text in enumerate(texts, start=1) if len(text) < MIN_TEXT_LAYER_CHARS)
    return PdfPages(len(texts), lacking)


def pdf_layer(pdf: bytes) -> PdfLayer:
    return guarded_read(lambda: _layer(opened_pdf(pdf)))


def page_count(pdf: bytes) -> int:
    return guarded_read(lambda: len(opened_pdf(pdf).pages))


def page_pdf(pdf: bytes, number: int) -> bytes:
    reader, count = guarded_read(lambda: _counted(pdf))
    if not 1 <= number <= count:
        raise ValueError(f"the PDF has no page {number}")
    return guarded_read(lambda: _single_page(reader, number))


def _layer(reader: PdfReader) -> PdfLayer:
    pages = tuple(page.extract_text() or "" for page in reader.pages)
    scanned = tuple(
        number
        for number, (page, text) in enumerate(zip(reader.pages, pages, strict=True), start=1)
        if len(text.strip()) < MIN_TEXT_LAYER_CHARS and _has_picture(page, number)
    )
    return PdfLayer(pages, scanned)


def _has_picture(page: PageObject, number: int) -> bool:
    try:
        return len(page.images) > 0
    except BROKEN_PDF as error:
        logger.warning("the pictures on page %d could not be listed (%s)", number, type(error).__name__)
        return False


def _counted(pdf: bytes) -> tuple[PdfReader, int]:
    reader = opened_pdf(pdf)
    return reader, len(reader.pages)


def _single_page(reader: PdfReader, number: int) -> bytes:
    writer = PdfWriter()
    writer.add_page(reader.pages[number - 1])
    written = BytesIO()
    writer.write(written)
    return written.getvalue()
