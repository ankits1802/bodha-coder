from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.ai.contracts import VisitTypeSource
from app.codes.billing_codes import Code
from app.codes.em import EM_FAMILIES, is_em_code
from app.codes.payer_rules import COMPLEXITY_ADD_ON
from app.codes.prolonged import PROLONGED_CODES

__all__ = [
    "CODE_CHANGE_ACTIONS",
    "COPIED_TEXT_SOURCE",
    "IF_KEPT",
    "LEVEL_UNREAD",
    "MEAT_ELEMENTS_KEY",
    "OUTSIDE_AI_SOURCE",
    "PATTERN_SOURCES",
    "REPEAT_VISIT_SOURCE",
    "SEVERE_AUDIT",
    "UNREAD_LEVEL_TITLE",
    "VISIT_ADD_ONS",
    "VISIT_KIND",
    "VISIT_PROPOSALS",
    "WITH_RAISE",
    "Encounter",
    "Finding",
    "has_verified_meat",
    "is_level_unread",
    "is_pattern_risk",
    "is_procedure",
]

CODE_CHANGE_ACTIONS = ("lower", "raise", "replace", "add", "remove", "review")
SEVERE_AUDIT = ("Critical",)
VISIT_KIND = "em"
VISIT_PROPOSALS = ("raise", "replace", "add")
LEVEL_UNREAD = "level_unread"
WITH_RAISE = "with_raise"
IF_KEPT = "units_if_visit_kept"
UNREAD_LEVEL_TITLE = "Visit level not read"
COPIED_TEXT_SOURCE = "copied_text"
REPEAT_VISIT_SOURCE = "repeat_visit"
OUTSIDE_AI_SOURCE = "outside_ai"
PATTERN_SOURCES = (COPIED_TEXT_SOURCE, REPEAT_VISIT_SOURCE, OUTSIDE_AI_SOURCE)
MEAT_ELEMENTS_KEY = "meat_elements"
MET_STATE = "met"
ASSESS_ELEMENT = "assess"
SUPPORTING_ELEMENTS = ("monitor", "evaluate", "treat")
VISIT_ADD_ONS = frozenset(
    {COMPLEXITY_ADD_ON, *PROLONGED_CODES, *(level.code for family in EM_FAMILIES for level in family.add_ons)}
)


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


def has_verified_meat(detail: Mapping[str, Any]) -> bool:
    elements = detail.get(MEAT_ELEMENTS_KEY)
    if not isinstance(elements, Mapping):
        return False
    met = {name for name, item in elements.items() if isinstance(item, Mapping) and item.get("state") == MET_STATE}
    return ASSESS_ELEMENT in met and not met.isdisjoint(SUPPORTING_ELEMENTS)


def is_procedure(code: Code) -> bool:
    return code.type == "CPT" and not is_em_code(code.code) and code.code not in VISIT_ADD_ONS
