from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass

from app.adapters.pdf_pages import page_count
from app.ai.errors import ModelTooLong
from app.core.config import get_settings

__all__ = [
    "CHARS_PER_TOKEN",
    "PDF_PAGE_TOKENS",
    "PROMPT_TOKENS",
    "ReadingLimits",
    "ReadingSize",
    "reading_size",
    "refuse_too_long",
    "too_long_reason",
]

CHARS_PER_TOKEN = 4
PDF_PAGE_TOKENS = 258
PROMPT_TOKENS = 50_000


@dataclass(frozen=True)
class ReadingSize:
    pages: int
    tokens: int


@dataclass(frozen=True)
class ReadingLimits:
    pages: int
    tokens: int


def reading_size(text: str | None, pages: int) -> ReadingSize:
    tokens = math.ceil(len(text or "") / CHARS_PER_TOKEN) + pages * PDF_PAGE_TOKENS + PROMPT_TOKENS
    return ReadingSize(pages, tokens)


def too_long_reason(size: ReadingSize, limits: ReadingLimits) -> str | None:
    if size.pages > limits.pages:
        return f"Too long to read: {size.pages:,} pages, limit {limits.pages:,}"
    if size.tokens > limits.tokens:
        return f"Too long to read: about {size.tokens:,} tokens, limit {limits.tokens:,}"
    return None


async def refuse_too_long(text: str | None, pdf: bytes) -> None:
    settings = get_settings()
    size = reading_size(text, await asyncio.to_thread(page_count, pdf))
    reason = too_long_reason(size, ReadingLimits(settings.gemini_pdf_pages, settings.gemini_input_tokens))
    if reason is not None:
        raise ModelTooLong(reason)
