from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.ai.contracts import VisitTypeSource

__all__ = [
    "CODE_CHANGE_ACTIONS",
    "COPIED_TEXT_SOURCE",
    "LEVEL_UNREAD",
    "OUTSIDE_AI_SOURCE",
    "PATTERN_SOURCES",
    "REPEAT_VISIT_SOURCE",
    "SEVERE_AUDIT",
    "UNREAD_LEVEL_TITLE",
    "VISIT_KIND",
    "Encounter",
    "Finding",
    "is_level_unread",
    "is_pattern_risk",
]

CODE_CHANGE_ACTIONS = ("lower", "raise", "replace", "add", "remove", "review")
SEVERE_AUDIT = ("Critical",)
VISIT_KIND = "em"
LEVEL_UNREAD = "level_unread"
UNREAD_LEVEL_TITLE = "Visit level not read"
COPIED_TEXT_SOURCE = "copied_text"
REPEAT_VISIT_SOURCE = "repeat_visit"
OUTSIDE_AI_SOURCE = "outside_ai"
PATTERN_SOURCES = (COPIED_TEXT_SOURCE, REPEAT_VISIT_SOURCE, OUTSIDE_AI_SOURCE)


@dataclass(frozen=True)
class Finding:
    kind: str
    key: str
    action: str
    title: str
    reasoning: str
    code_before: str | None = None
    code_after: str | None = None
    evidence: tuple[str, ...] = ()
    severity: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    default_choice: str = "accept"


@dataclass(frozen=True, slots=True)
class Encounter:
    place_code: str
    service_date: date
    practice_coders: bool = True
    payer_plan: str | None = None
    physician: bool = False
    provider_name: str = ""
    visit_type: str | None = None
    visit_type_source: VisitTypeSource | None = None


def is_pattern_risk(finding: Finding) -> bool:
    return finding.kind == "audit_risk" and finding.detail.get("source") in PATTERN_SOURCES


def is_level_unread(finding: Finding) -> bool:
    return finding.kind == VISIT_KIND and finding.detail.get(LEVEL_UNREAD) is True
