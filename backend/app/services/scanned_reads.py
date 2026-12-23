from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace

from app.adapters import documents
from app.adapters.ocr import OcrRefused, OcrUnavailable, PageLines, PageReader
from app.adapters.pdf_text import DocumentUnreadable
from app.ai.contracts import ModelClient, PdfLayer, ReviewInputs, ReviewOutcome
from app.ai.page_transcripts import with_words
from app.ai.transcription import SCAN_PAGE_CAP, pages_to_transcribe
from app.core.deadlines import Deadline

__all__ = [
    "OCR_READ_AT_ONCE",
    "OCR_READ_SECONDS",
    "page_text",
    "read_every_page",
    "read_pages",
    "reading_scans",
    "with_page_text",
]

OCR_READ_AT_ONCE = 4
OCR_READ_SECONDS = 120
OCR_ROUNDS = 4
OCR_ROUND_WAIT = 2.0
Reviewer = Callable[[ModelClient, ReviewInputs], Awaitable[ReviewOutcome]]

logger = logging.getLogger(__name__)


def reading_scans(review: Reviewer, reader: PageReader) -> Reviewer:
    async def review_with_page_text(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        read = await with_page_text(inputs, reader)
        outcome = await review(client, read)
        if read is inputs or outcome.report.extracted_text is not None:
            return outcome
        return replace(outcome, report=outcome.report.model_copy(update={"extracted_text": read.note_text}))

    return review_with_page_text


async def with_page_text(inputs: ReviewInputs, reader: PageReader) -> ReviewInputs:
    pages, layer = pages_to_transcribe(inputs), inputs.pdf_layer
    if not pages or layer is None or not inputs.pdf or len(pages) > SCAN_PAGE_CAP:
        return inputs
    read = await read_pages(inputs.pdf, pages, reader)
    if not read:
        return inputs
    texts = tuple(with_words(text, read.get(number, "")) for number, text in enumerate(layer.pages, start=1))
    merged = PdfLayer(texts, tuple(number for number in pages if number not in read))
    return replace(inputs, note_text=merged.text or None, pdf_layer=merged)


def page_text(lines: PageLines) -> str:
    return "\n".join(" ".join(word.text for word in line) for line in lines).strip()


async def read_pages(
    pdf: bytes, pages: tuple[int, ...], reader: PageReader, *, seconds: float = OCR_READ_SECONDS
) -> dict[int, str]:
    read: dict[int, str] = {}
    slots = asyncio.Semaphore(OCR_READ_AT_ONCE)
    try:
        async with asyncio.timeout(seconds), asyncio.TaskGroup() as group:
            for number in pages:
                group.create_task(_read_page(pdf, number, reader, slots, read))
    except* (OcrUnavailable, TimeoutError):
        logger.warning("page reading stopped with %d pages left", len(pages) - len(read))
    return read


async def read_every_page(
    pdf: bytes, pages: tuple[int, ...], reader: PageReader, *, seconds: float, wait: float = OCR_ROUND_WAIT
) -> dict[int, str]:
    read: dict[int, str] = {}
    deadline = Deadline.after(seconds)
    for turn in range(OCR_ROUNDS):
        left = tuple(number for number in pages if number not in read)
        if not left or deadline.passed:
            break
        await asyncio.sleep(wait * turn)
        read |= await read_pages(pdf, left, reader, seconds=deadline.capped(seconds))
    return read


async def _read_page(
    pdf: bytes, number: int, reader: PageReader, slots: asyncio.Semaphore, read: dict[int, str]
) -> None:
    async with slots:
        try:
            page = await documents.page_pdf(pdf, number)
            text = page_text(await reader.read_page(page))
        except (DocumentUnreadable, OcrRefused, ValueError):
            return
    if text:
        read[number] = text
