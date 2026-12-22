from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.ai.json_text import parse_json_loose
from app.core.quotes import NoteQuotes

__all__ = [
    "LEFT_OUT",
    "WINDOW_OVERLAP",
    "WINDOW_PAGES",
    "PageAnswer",
    "PageKind",
    "QuotedValue",
    "read_page_answers",
    "windows",
]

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


def windows(count: int) -> tuple[range, ...]:
    if count < 1:
        raise ValueError("a file needs at least one page")
    step = WINDOW_PAGES - WINDOW_OVERLAP
    starts = range(1, max(count - WINDOW_OVERLAP, 1) + 1, step)
    return tuple(range(start, min(start + WINDOW_PAGES, count + 1)) for start in starts)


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
