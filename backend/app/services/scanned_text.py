from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.adapters.ocr import OcrRefused, OcrUnavailable, PageReader, page_text
from app.adapters.pdf_pages import page_pdf
from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS, DocumentUnreadable
from app.core.deadlines import Deadline

__all__ = [
    "OCR_AT_ONCE",
    "OCR_FIRST_PAGES",
    "OCR_PAGE_SECONDS",
    "OCR_SECONDS",
    "PageScanner",
    "page_scanner",
    "pages_to_scan",
    "with_scanned_text",
]

logger = logging.getLogger("bodha.ocr")
OCR_FIRST_PAGES = 5
OCR_AT_ONCE = 4
OCR_PAGE_SECONDS = 20.0
OCR_SECONDS = 75.0


@dataclass(frozen=True)
class PageScanner:
    reader: PageReader
    gate: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(OCR_AT_ONCE))
    deadline: Deadline = field(default_factory=lambda: Deadline.after(OCR_SECONDS))


def page_scanner(reader: PageReader | None, *, deadline: Deadline | None = None) -> PageScanner | None:
    if reader is None:
        return None
    return PageScanner(reader) if deadline is None else PageScanner(reader, deadline=deadline)


def pages_to_scan(pages: Sequence[str]) -> tuple[int, ...]:
    last = len(pages)
    return tuple(
        number
        for number, text in enumerate(pages, start=1)
        if len(text.strip()) < MIN_TEXT_LAYER_CHARS and (number <= OCR_FIRST_PAGES or number == last)
    )


async def with_scanned_text(pdf: bytes, pages: tuple[str, ...], scanner: PageScanner | None) -> tuple[str, ...]:
    chosen = pages_to_scan(pages) if scanner is not None else ()
    if scanner is None or not chosen:
        return pages
    read = await asyncio.gather(*(_scanned(pdf, number, scanner) for number in chosen))
    found = dict(zip(chosen, read, strict=True))
    return tuple(found.get(number) or text for number, text in enumerate(pages, start=1))


async def _scanned(pdf: bytes, number: int, scanner: PageScanner) -> str | None:
    async with scanner.gate:
        if scanner.deadline.passed:
            return None
        try:
            page = await asyncio.to_thread(page_pdf, pdf, number)
            lines = await asyncio.wait_for(scanner.reader.read_page(page), scanner.deadline.capped(OCR_PAGE_SECONDS))
        except (DocumentUnreadable, OcrRefused, OcrUnavailable, TimeoutError) as error:
            logger.warning("page %d of a file was not read before upload (%s)", number, type(error).__name__)
            return None
    return page_text(lines)
