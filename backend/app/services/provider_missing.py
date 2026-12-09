from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest
from app.services.addendum_text import topic_of
from app.services.level_questions import LEVEL_QUESTION_PREFIX, LEVEL_SUPPORT_KEY
from app.services.provider_levels import RAISE, level_rows, stored_direction

__all__ = [
    "DIAGNOSIS",
    "MEDICAL_NECESSITY",
    "MISSING_KINDS",
    "OTHER",
    "SHORT_ELEMENTS",
    "VISIT_LEVEL",
    "MissingItem",
    "MissingKind",
    "by_kind",
    "level_items",
    "missing_items",
    "question_item",
    "question_kind",
    "summed_kinds",
]

VISIT_LEVEL = "visit_level"
MEDICAL_NECESSITY = "medical_necessity"
DIAGNOSIS = "diagnosis"
OTHER = "other"
MISSING_KINDS = (VISIT_LEVEL, MEDICAL_NECESSITY, DIAGNOSIS, OTHER)
SHORT_ELEMENTS = ("problems", "data", "risk")
DIAGNOSIS_KEY_PREFIX = "dx:"
OPEN_STATUS = "sent"
MEAT_WORDS = re.compile(
    r"\b(?:plans?|planned|manag\w*|medications?|treat\w*|decisions?|monitor\w*|evaluat\w*|assessed|response"
    r"|necessity)\b",
    re.IGNORECASE,
)
SPECIFICITY_WORDS = re.compile(
    r"\b(?:types?|stages?|acuity|acute|chronic|laterality|severity|cause|specific\w*|status|controlled"
    r"|uncontrolled|exacerbation|complications?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MissingItem:
    kind: str
    element: str | None = None


@dataclass(frozen=True)
class MissingKind:
    kind: str
    count: int
    elements: tuple[str, ...]


async def missing_items(db: AsyncSession, request: AddendumRequest) -> list[MissingItem]:
    if request.status != OPEN_STATUS:
        return []
    if request.purpose == LEVEL_CHANGE_PURPOSE:
        return level_items(stored_direction(request), await level_rows(db, request) or [])
    return [question_item(question) for question in request.questions]


def level_items(direction: str | None, rows: Sequence[Mapping[str, Any]]) -> list[MissingItem]:
    if direction == RAISE:
        return []
    short = [str(row["element"]) for row in rows if row.get("met") is False and row.get("element") in SHORT_ELEMENTS]
    return [MissingItem(VISIT_LEVEL, element) for element in short] or [MissingItem(VISIT_LEVEL)]


def question_item(question: Mapping[str, Any]) -> MissingItem:
    kind = question_kind(question)
    element = str(question.get("key") or "").removeprefix(LEVEL_QUESTION_PREFIX)
    return MissingItem(kind, element if kind == VISIT_LEVEL and element in SHORT_ELEMENTS else None)


def question_kind(question: Mapping[str, Any]) -> str:
    key = str(question.get("key") or "")
    if key == LEVEL_SUPPORT_KEY or key.startswith(LEVEL_QUESTION_PREFIX):
        return VISIT_LEVEL
    if key.startswith(DIAGNOSIS_KEY_PREFIX):
        return DIAGNOSIS
    asked = topic_of(str(question.get("text") or ""))
    if MEAT_WORDS.search(asked):
        return MEDICAL_NECESSITY
    if SPECIFICITY_WORDS.search(asked):
        return DIAGNOSIS
    return OTHER


def summed_kinds(groups: Sequence[Sequence[MissingKind]]) -> list[MissingKind]:
    counts: Counter[str] = Counter()
    for group in groups:
        counts.update({kind.kind: kind.count for kind in group})
    found = {element for group in groups for kind in group for element in kind.elements}
    elements = tuple(element for element in SHORT_ELEMENTS if element in found)
    return [
        MissingKind(kind, counts[kind], elements if kind == VISIT_LEVEL else ())
        for kind in MISSING_KINDS
        if counts[kind]
    ]


def by_kind(items: Sequence[MissingItem]) -> list[MissingKind]:
    elements = tuple(element for element in SHORT_ELEMENTS if MissingItem(VISIT_LEVEL, element) in items)
    counts = Counter(item.kind for item in items if item.element is None)
    counts[VISIT_LEVEL] += len(elements)
    return [
        MissingKind(kind, counts[kind], elements if kind == VISIT_LEVEL else ())
        for kind in MISSING_KINDS
        if counts[kind]
    ]
