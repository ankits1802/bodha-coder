from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.ai.contracts import ModelClient, ModelReply, ModelRequest
from app.ai.errors import ModelRefused
from app.ai.json_text import parse_json_loose
from app.ai.prompts.note_boundaries import BOUNDARIES_SYSTEM, BOUNDARIES_TASK, PAGES_HEADING
from app.ai.schema import gemini_schema, without_bounds
from app.core.quotes import NoteQuotes

__all__ = [
    "BOUNDARIES_VERSION",
    "LEFT_OUT",
    "UNREADABLE_BOUNDARIES",
    "WINDOW_OVERLAP",
    "WINDOW_PAGES",
    "PageAnswer",
    "PageKind",
    "QuotedValue",
    "WindowReading",
    "ask_boundaries",
    "boundaries_request",
    "read_page_answers",
    "windows",
]

BOUNDARIES_VERSION = "2026.12.1"
UNREADABLE_BOUNDARIES = "The model's answer about the notes in this file could not be read."
ANSWER_TRIES = 2
WINDOW_PAGES = 40
WINDOW_OVERLAP = 5
LEFT_OUT = 0
PageKind = Literal["note", "addendum", "attachment", "lab", "cover", "blank", "other"]
QUOTED_FIELDS = ("patient", "birthDate", "serviceDate", "provider")

logger = logging.getLogger(__name__)


class QuotedValue(BaseModel):
    value: str = ""
    quote: str = ""


class PageAnswer(BaseModel):
    page: int
    kind: PageKind
    note: int = Field(default=LEFT_OUT, ge=LEFT_OUT)
    secondNote: bool = False
    patient: QuotedValue = Field(default_factory=QuotedValue)
    birthDate: QuotedValue = Field(default_factory=QuotedValue)
    serviceDate: QuotedValue = Field(default_factory=QuotedValue)
    provider: QuotedValue = Field(default_factory=QuotedValue)


class _WindowAnswer(BaseModel):
    pages: list[PageAnswer]


@dataclass(frozen=True)
class WindowReading:
    pages: tuple[PageAnswer, ...]
    replies: tuple[ModelReply, ...]


def windows(count: int) -> tuple[range, ...]:
    if count < 1:
        raise ValueError("a file needs at least one page")
    step = WINDOW_PAGES - WINDOW_OVERLAP
    starts = range(1, max(count - WINDOW_OVERLAP, 1) + 1, step)
    return tuple(range(start, min(start + WINDOW_PAGES, count + 1)) for start in starts)


def boundaries_request(texts: Mapping[int, str]) -> ModelRequest:
    payload = {"pages": [{"page": page, "text": text} for page, text in sorted(texts.items())]}
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    return ModelRequest(f"{BOUNDARIES_TASK}\n{PAGES_HEADING}\n{body}\n", _boundaries_schema(), BOUNDARIES_SYSTEM)


async def ask_boundaries(client: ModelClient, texts: Mapping[int, str], pdf: bytes | None) -> WindowReading:
    request = boundaries_request(texts)
    replies: list[ModelReply] = []
    while len(replies) < ANSWER_TRIES:
        reply = await client.generate(request.prompt, schema=request.schema, pdf=pdf, system=request.system)
        replies.append(reply)
        found = read_page_answers(reply.text, texts)
        if found is not None:
            return WindowReading(found, tuple(replies))
    raise ModelRefused(UNREADABLE_BOUNDARIES, spent=tuple(replies))


def _boundaries_schema() -> dict[str, Any]:
    return without_bounds(gemini_schema(_WindowAnswer))


def read_page_answers(text: str, texts: Mapping[int, str]) -> tuple[PageAnswer, ...] | None:
    try:
        found = _WindowAnswer.model_validate(parse_json_loose(text)).pages
    except (ValueError, ValidationError):
        logger.warning("the note boundaries answer is not valid JSON of the schema (%d characters)", len(text))
        return None
    if not _each_page_once(found, texts):
        logger.warning("the note boundaries answer has %d records for %d pages", len(found), len(texts))
        return None
    return tuple(_quoted(item, texts[item.page]) for item in sorted(found, key=lambda item: item.page))


def _each_page_once(found: Sequence[PageAnswer], texts: Mapping[int, str]) -> bool:
    return sorted(item.page for item in found) == sorted(texts)


def _quoted(item: PageAnswer, text: str) -> PageAnswer:
    quotes = NoteQuotes(text)
    unproved = [name for name in QUOTED_FIELDS if not quotes.contains(getattr(item, name).quote)]
    return item.model_copy(update={name: QuotedValue() for name in unproved})
