from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.core.errors import Invalid
from app.core.security import digest
from app.services.addendum_text import topic_of

__all__ = [
    "LABEL_WORDS",
    "MAX_QUOTE",
    "MAX_WRITTEN",
    "NO_CODES",
    "NO_LABELS",
    "NO_MONEY",
    "NOT_IN_NOTE",
    "WRITTEN_PREFIX",
    "WrittenInput",
    "WrittenQuestion",
    "free_of_labels",
    "is_written_key",
    "leading_reason",
    "plain_for_provider",
    "refuse_label_wording",
    "refuse_leading_wording",
    "sendable",
    "written_key",
    "written_question",
    "written_questions",
]

WRITTEN_PREFIX = "written:"
KEY_DIGITS = 12
MIN_LENGTH = 3
MAX_LENGTH = 1000
MAX_QUOTE = 500
MAX_WRITTEN = 10
MONEY_WORDS = re.compile(
    r"\$|\b(dollars?|reimburs\w*|payments?|paid|pays?|revenue|rvus?|fees?|charges?|money)\b", re.IGNORECASE
)
CPT_CODE = re.compile(r"\b\d{4}[0-9FTU]\b")
HCPCS_CODE = re.compile(r"\b[A-V]\d{4}\b")
ICD_CODE = re.compile(r"\b[A-Z]\d[0-9AB](?:\.[0-9A-TV-Z]{1,4}|[0-9A-TV-Z]{1,4})?\b")
NOT_CODES = frozenset(("B12", "T10", "T11", "T12", "U100", "U200", "U300", "U500"))
LABEL_WORDS = re.compile(
    r"\b(?:visit levels?|levels? of service|(?:high|low|moderate|higher|lower)[- ]level|"
    r"levels?[- ]?(?:[1-5]|i{1,3}v?|v)(?![.,]?\d)|up-?cod\w*|down-?cod\w*|over-?cod\w*|under-?cod\w*|"
    r"\w*bill\w*|claims?|audit\w*|compliance|risk[- ]adjust\w*|hccs?|raf|e/m|e ?& ?m|mdm|"
    r"decision[- ]making|complexity|cpt|icd(?:-10)?(?:-cm)?|(?<!full )(?<!no )codes?(?! status)|coding|coded|"
    r"coders?|modifiers?|cms|denials?|insurers?|overpa\w*|payers?|payors?|insurance|medicare|medicaid)\b",
    re.IGNORECASE,
)
TOO_SHORT = "write the question"
TOO_LONG = f"keep each question to {MAX_LENGTH} characters"
NO_MONEY = "a question to the provider never mentions payment"
NO_CODES = "a question to the provider never names a code"
NO_LABELS = (
    "a question to the provider never mentions billing, coding, codes, visit levels, complexity, audits or payers: "
    "edit it before sending"
)
NOT_IN_NOTE = "quote the note's own words"


@dataclass(frozen=True)
class WrittenQuestion:
    key: str
    text: str


@dataclass(frozen=True)
class WrittenInput:
    text: str
    quote: str | None = None


def leading_reason(text: str) -> str | None:
    if MONEY_WORDS.search(text):
        return NO_MONEY
    if CPT_CODE.search(text) or HCPCS_CODE.search(text):
        return NO_CODES
    if any(found.group(0) not in NOT_CODES for found in ICD_CODE.finditer(text)):
        return NO_CODES
    return None


def refuse_leading_wording(text: str) -> None:
    reason = leading_reason(text)
    if reason:
        raise Invalid(reason)


def refuse_label_wording(*texts: str) -> None:
    for text in texts:
        refuse_leading_wording(text)
        if LABEL_WORDS.search(text):
            raise Invalid(NO_LABELS)


def sendable(text: str) -> bool:
    wording = " ".join(text.split())
    return MIN_LENGTH <= len(wording) <= MAX_LENGTH and leading_reason(wording) is None


def plain_for_provider(text: str) -> bool:
    return sendable(text) and LABEL_WORDS.search(text) is None


def free_of_labels(text: str) -> bool:
    return leading_reason(text) is None and LABEL_WORDS.search(text) is None


def written_key(text: str) -> str:
    return f"{WRITTEN_PREFIX}{digest(' '.join(text.split()).casefold())[:KEY_DIGITS]}"


def written_question(text: str) -> WrittenQuestion:
    wording = " ".join(text.split())
    if len(wording) < MIN_LENGTH:
        raise Invalid(TOO_SHORT)
    if len(wording) > MAX_LENGTH:
        raise Invalid(TOO_LONG)
    refuse_label_wording(wording)
    return WrittenQuestion(written_key(wording), wording)


def is_written_key(key: str) -> bool:
    return key.startswith(WRITTEN_PREFIX)


def written_questions(written: Sequence[WrittenInput], *, open_option: str, note_text: str) -> list[dict[str, Any]]:
    if len(written) > MAX_WRITTEN:
        raise Invalid(f"write at most {MAX_WRITTEN} questions of your own")
    asked = [(written_question(item.text), _quote(item.quote, note_text)) for item in written]
    if len({question.key for question, _ in asked}) < len(asked):
        raise Invalid("the same question is written twice")
    return [
        {
            "key": question.key,
            "text": question.text,
            "topic": topic_of(question.text),
            "context": [quote] if quote else [],
            "options": [open_option],
        }
        for question, quote in asked
    ]


def _quote(quote: str | None, note_text: str) -> str | None:
    words = " ".join((quote or "").split())
    if not words:
        return None
    if len(words) > MAX_QUOTE or words.casefold() not in " ".join(note_text.split()).casefold():
        raise Invalid(NOT_IN_NOTE)
    return words
