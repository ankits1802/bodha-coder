from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.core.errors import Invalid
from app.core.security import digest

__all__ = [
    "MAX_WRITTEN",
    "NO_CODES",
    "NO_MONEY",
    "WRITTEN_PREFIX",
    "WrittenQuestion",
    "is_written_key",
    "written_question",
    "written_questions",
]

WRITTEN_PREFIX = "written:"
KEY_DIGITS = 12
MIN_LENGTH = 3
MAX_LENGTH = 1000
MAX_WRITTEN = 5
MONEY_WORDS = re.compile(
    r"\$|\b(dollars?|reimburs\w*|payments?|paid|pays?|revenue|rvus?|fees?|charges?|money)\b", re.IGNORECASE
)
VISIT_CODE = re.compile(r"\b99\d{3}\b")
TOO_SHORT = "write the question"
TOO_LONG = f"keep each question to {MAX_LENGTH} characters"
NO_MONEY = "a question to the provider never mentions payment"
NO_CODES = "a question to the provider never names a visit code"


@dataclass(frozen=True)
class WrittenQuestion:
    key: str
    text: str


def written_question(text: str) -> WrittenQuestion:
    wording = " ".join(text.split())
    if len(wording) < MIN_LENGTH:
        raise Invalid(TOO_SHORT)
    if len(wording) > MAX_LENGTH:
        raise Invalid(TOO_LONG)
    if MONEY_WORDS.search(wording):
        raise Invalid(NO_MONEY)
    if VISIT_CODE.search(wording):
        raise Invalid(NO_CODES)
    return WrittenQuestion(f"{WRITTEN_PREFIX}{digest(wording.casefold())[:KEY_DIGITS]}", wording)


def is_written_key(key: str) -> bool:
    return key.startswith(WRITTEN_PREFIX)


def written_questions(written: Sequence[str], *, open_option: str) -> list[dict[str, Any]]:
    if len(written) > MAX_WRITTEN:
        raise Invalid(f"write at most {MAX_WRITTEN} questions of your own")
    asked = [written_question(text) for text in written]
    if len({item.key for item in asked}) < len(asked):
        raise Invalid("the same question is written twice")
    return [{"key": item.key, "text": item.text, "context": [], "options": [open_option]} for item in asked]
