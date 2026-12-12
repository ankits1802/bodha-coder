from __future__ import annotations

import pytest

from app.ai.errors import ModelTooLong
from app.core.config import get_settings
from app.services.reading_limits import ReadingLimits, ReadingSize, reading_size, refuse_too_long, too_long_reason
from tests.large_notes import blank_pages_pdf

LIMITS = ReadingLimits(pages=1_000, tokens=1_048_576)


def test_the_estimate_counts_the_text_the_pages_and_the_prompt():
    assert reading_size("x" * 4_001, 10) == ReadingSize(pages=10, tokens=1_001 + 2_580 + 50_000)
    assert reading_size(None, 3) == ReadingSize(pages=3, tokens=774 + 50_000)


@pytest.mark.parametrize(
    ("size", "reason"),
    [
        (ReadingSize(1_000, 1_048_576), None),
        (ReadingSize(1_001, 300_000), "Too long to read: 1,001 pages, limit 1,000"),
        (ReadingSize(400, 1_048_577), "Too long to read: about 1,048,577 tokens, limit 1,048,576"),
        (ReadingSize(1_200, 2_000_000), "Too long to read: 1,200 pages, limit 1,000"),
    ],
)
def test_a_note_is_too_long_only_past_a_limit_and_the_reason_names_it(size, reason):
    assert too_long_reason(size, LIMITS) == reason


async def test_the_limits_come_from_the_settings(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_pdf_pages", 4)
    await refuse_too_long("Short note.", blank_pages_pdf(4))
    with pytest.raises(ModelTooLong, match=r"^Too long to read: 5 pages, limit 4$"):
        await refuse_too_long("Short note.", blank_pages_pdf(5))
