from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.services.query_options import OTHER_ANSWER

__all__ = [
    "MAX_WORDING",
    "Answer",
    "addendum_body",
    "asked_sentence",
    "calendar_day",
    "final_sentence",
    "late_entry_header",
    "signed_text",
    "statement",
    "topic_of",
]

MAX_WORDING = 4000
TOPIC_LENGTH = 80
ENDINGS = ".?!"
TRAILING = " .?!:;,"
SENTENCES = re.compile(r"(?<=[.?!])\s+")
LEAD_IN = re.compile(
    r"^(?:please|kindly|can you|could you|would you)\s+"
    r"(?:clarify|specify|document|indicate|confirm|describe|state|note)\s+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Answer:
    key: str
    choice: str
    comment: str | None


def calendar_day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def final_sentence(text: str) -> str:
    sentences = [part for part in SENTENCES.split(" ".join(text.split())) if part]
    return sentences[-1] if sentences else ""


def asked_sentence(text: str) -> str:
    label = LEAD_IN.sub("", final_sentence(text)).rstrip(TRAILING)
    return label[:1].upper() + label[1:]


def topic_of(text: str) -> str:
    label = asked_sentence(text)
    if len(label) <= TOPIC_LENGTH:
        return label
    return label[:TOPIC_LENGTH].rsplit(" ", 1)[0].rstrip(TRAILING)


def late_entry_header(signer: str, *, signed_on: date, visit_on: date) -> str:
    return f"Late entry by {signer} on {calendar_day(signed_on)} for the visit of {calendar_day(visit_on)}:"


def statement(question: Mapping[str, Any], answer: Answer) -> str | None:
    reply = _reply(answer)
    if not reply:
        return None
    topic = str(question.get("topic") or topic_of(str(question["text"]))).rstrip(TRAILING)
    return f"{topic}: {reply}"


def addendum_body(questions: Sequence[Mapping[str, Any]], answers: Sequence[Answer]) -> str:
    by_key = {answer.key: answer for answer in answers}
    lines = [statement(question, by_key[question["key"]]) for question in questions if question["key"] in by_key]
    return "\n".join(line for line in lines if line)


def signed_text(header: str, body: str) -> str:
    return f"{header}\n{body.strip()}"


def _reply(answer: Answer) -> str:
    said = " ".join((answer.comment or "").split())
    if answer.choice == OTHER_ANSWER:
        return _sentence(said)
    if not answer.choice.strip():
        return ""
    return " ".join(part for part in (_sentence(answer.choice), _sentence(said)) if part)


def _sentence(text: str) -> str:
    words = " ".join(text.split())
    if not words:
        return ""
    return words if words[-1] in ENDINGS else f"{words}."
