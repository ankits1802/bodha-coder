from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.em import is_accept_only
from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest
from app.services.addendum_text import asked_sentence
from app.services.fix_items import (
    FINDING,
    MISSING,
    NECESSITY,
    SPECIFICITY,
    FixListing,
    fix_rank,
    fix_section,
    question_detail,
    question_listing,
)
from app.services.level_questions import LEVEL_QUESTION_PREFIX, LEVEL_SUPPORT_KEY
from app.services.provider_levels import RAISE, LevelPair, level_rows, request_change, stored_direction
from app.services.written_questions import plain_for_provider

__all__ = [
    "DIAGNOSIS",
    "MEDICAL_NECESSITY",
    "MISSING_ELEMENT",
    "MISSING_KINDS",
    "OTHER",
    "REVIEW_FINDING",
    "SHORT_ELEMENTS",
    "VISIT_LEVEL",
    "MissingItem",
    "MissingKind",
    "ProviderFix",
    "by_kind",
    "fix_lines",
    "level_items",
    "missing_items",
    "ordered_questions",
    "question_fix",
    "question_item",
    "question_kind",
    "summed_kinds",
]

VISIT_LEVEL = "visit_level"
MISSING_ELEMENT = "missing"
MEDICAL_NECESSITY = "medical_necessity"
DIAGNOSIS = "diagnosis"
REVIEW_FINDING = "finding"
OTHER = "other"
MISSING_KINDS = (VISIT_LEVEL, MISSING_ELEMENT, MEDICAL_NECESSITY, DIAGNOSIS, REVIEW_FINDING, OTHER)
SHORT_ELEMENTS = ("problems", "data", "risk")
DIAGNOSIS_KEY_PREFIX = "dx:"
OPEN_STATUS = "sent"
FIX_KINDS = {MISSING: MISSING_ELEMENT, NECESSITY: MEDICAL_NECESSITY, SPECIFICITY: DIAGNOSIS, FINDING: REVIEW_FINDING}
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
class ProviderFix:
    kind: str
    text: str | None
    element: str | None
    section: str
    detail: str | None = None
    listing: FixListing | None = None


@dataclass(frozen=True)
class MissingKind:
    kind: str
    count: int
    elements: tuple[str, ...]


async def missing_items(db: AsyncSession, request: AddendumRequest) -> list[MissingItem]:
    if request.status != OPEN_STATUS:
        return []
    if request.purpose == LEVEL_CHANGE_PURPOSE:
        change = await request_change(db, request)
        return level_items(stored_direction(request), change, await level_rows(db, request) or [])
    return [question_item(question) for question in request.questions]


async def fix_lines(db: AsyncSession, request: AddendumRequest) -> list[ProviderFix]:
    if request.purpose == LEVEL_CHANGE_PURPOSE:
        return [ProviderFix(item.kind, None, item.element, MISSING) for item in await missing_items(db, request)]
    if request.status != OPEN_STATUS:
        return []
    return [question_fix(question) for question in ordered_questions(request.questions)]


def ordered_questions[T: Mapping[str, Any]](questions: Sequence[T]) -> list[T]:
    return sorted(questions, key=_question_rank)


def question_fix(question: Mapping[str, Any]) -> ProviderFix:
    item = question_item(question)
    text = " ".join(str(question.get("text") or "").split())
    section = fix_section(question.get("fix_group"))
    if not plain_for_provider(text):
        return ProviderFix(item.kind, None, item.element, section)
    return ProviderFix(item.kind, text, item.element, section, question_detail(question), question_listing(question))


def level_items(direction: str | None, change: LevelPair, rows: Sequence[Mapping[str, Any]]) -> list[MissingItem]:
    if direction == RAISE or is_accept_only(*change):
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
    if question.get("fix_group") in FIX_KINDS:
        return FIX_KINDS[str(question["fix_group"])]
    if key.startswith(DIAGNOSIS_KEY_PREFIX):
        return DIAGNOSIS
    asked = asked_sentence(str(question.get("text") or ""))
    if SPECIFICITY_WORDS.search(asked):
        return DIAGNOSIS
    if MEAT_WORDS.search(asked):
        return MEDICAL_NECESSITY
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


def _question_rank(question: Mapping[str, Any]) -> tuple[int, bool]:
    return fix_rank(fix_section(question.get("fix_group"))), question_listing(question) is None
