from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.ai.bundle import validated_parts
from app.ai.bundle_calls import Call, ask_for
from app.ai.contracts import ModelClient, PdfLayer, ReviewInputs
from app.ai.errors import ModelTooLong
from app.ai.json_text import parse_json_loose
from app.ai.page_transcripts import with_transcribed_pages
from app.ai.parts import Part
from app.ai.prompts.context import note_text_to_review

__all__ = [
    "PAGES_PER_TRANSCRIPTION",
    "SCAN_PAGE_CAP",
    "TRANSCRIPTIONS_AT_ONCE",
    "Transcription",
    "pages_to_transcribe",
    "transcribed",
]

PAGES_PER_TRANSCRIPTION = 10
TRANSCRIPTIONS_AT_ONCE = 3
SCAN_PAGE_CAP = 120
ASKS_PER_PAGES = 2
TOO_MANY_PAGES = "the PDF has {count} pages without a text layer, more than the {cap} pages Bodha transcribes"
TRANSCRIPT: tuple[Part, ...] = ("extracted_text",)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Transcription:
    inputs: ReviewInputs
    text: str | None = None
    calls: tuple[Call, ...] = ()
    pages_not_read: tuple[int, ...] = ()


async def transcribed(client: ModelClient, inputs: ReviewInputs) -> Transcription:
    pages = pages_to_transcribe(inputs)
    if pages is None:
        return Transcription(inputs)
    if len(pages) > SCAN_PAGE_CAP:
        raise ModelTooLong(TOO_MANY_PAGES.format(count=len(pages), cap=SCAN_PAGE_CAP))
    slots = asyncio.Semaphore(TRANSCRIPTIONS_AT_ONCE)
    groups = [pages[start : start + PAGES_PER_TRANSCRIPTION] for start in range(0, len(pages), PAGES_PER_TRANSCRIPTION)]
    answers = await _all_or_none([_transcribe(client, inputs, group, slots) for group in groups or [()]])
    calls = tuple(call for _, asked in answers for call in asked)
    missed = tuple(page for group, (text, _) in zip(groups, answers, strict=False) if text is None for page in group)
    transcript = "\n".join(text for text, _ in answers if text)
    if not transcript:
        return Transcription(replace(inputs, pdf_layer=None), None, calls, missed)
    kept = with_transcribed_pages(inputs.pdf_layer, transcript) if inputs.pdf_layer is not None else transcript
    return Transcription(replace(inputs, note_text=kept, pdf_layer=None), kept, calls, missed)


async def _all_or_none[T](reads: Sequence[Coroutine[Any, Any, T]]) -> list[T]:
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(read) for read in reads]
    except ExceptionGroup as failed:
        raise failed.exceptions[0] from failed
    return [task.result() for task in tasks]


def pages_to_transcribe(inputs: ReviewInputs) -> tuple[int, ...] | None:
    layer = inputs.pdf_layer
    if not inputs.pdf:
        return None
    if note_text_to_review(inputs) is not None:
        return layer.scanned if layer is not None and layer.scanned else None
    if layer is None:
        return ()
    return layer.scanned or tuple(range(1, len(layer.pages) + 1))


async def _transcribe(
    client: ModelClient, inputs: ReviewInputs, pages: tuple[int, ...], slots: asyncio.Semaphore
) -> tuple[str | None, tuple[Call, ...]]:
    asked = replace(inputs, note_text=None, pdf_layer=PdfLayer((), pages) if pages else None)
    calls: list[Call] = []
    async with slots:
        for _ in range(ASKS_PER_PAGES):
            call = await ask_for(client, asked, TRANSCRIPT)
            calls.append(call)
            text = _transcript(call)
            if text is not None:
                return text, tuple(calls)
    logger.warning("pages %s were not transcribed: the answer could not be read", pages or "of the PDF")
    return None, tuple(calls)


def _transcript(call: Call) -> str | None:
    try:
        valid = validated_parts(parse_json_loose(call[1].text), TRANSCRIPT, ())
    except ValueError:
        return None
    return valid.get("extracted_text")
