from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.codes.billing_codes import is_known_cpt
from app.codes.cms_codes import code_standing
from app.codes.required_elements import REQUIRED_ELEMENTS, ElementCheck, element_check

__all__ = [
    "ALL_OF",
    "ANSWERS",
    "BILLED_CODE_IN",
    "CUSTOM",
    "DRAFTED_KINDS",
    "DRAFT_REASONS",
    "FLAGGED",
    "INCOMPLETE",
    "MAX_COMBINED",
    "MAX_QUESTION_CHARACTERS",
    "MAX_RULE_CODES",
    "MET",
    "MIN_COMBINED",
    "NOTE_RULE_STATUSES",
    "NOT_APPLICABLE",
    "NOT_CHECKED",
    "NOT_SENT",
    "OUTSIDE_RECORDS",
    "REQUIRED_ELEMENTS",
    "REQUIRED_ELEMENT_ABSENT",
    "RULE_ID_LENGTH",
    "RULE_KINDS",
    "UNMAPPED_REASONS",
    "ElementCheck",
    "NoteFacts",
    "RuleSpec",
    "checked_params",
    "element_check",
    "hit_rule_ids",
    "in_code_scope",
    "rule_part_ids",
    "rule_status",
    "shown_status",
    "unchecked_rule_ids",
]

CUSTOM = "custom"
REQUIRED_ELEMENT_ABSENT = "required_element_absent"
BILLED_CODE_IN = "billed_code_in"
ALL_OF = "all_of"
RULE_KINDS = (CUSTOM, REQUIRED_ELEMENT_ABSENT, BILLED_CODE_IN, ALL_OF)
DRAFTED_KINDS = (CUSTOM, REQUIRED_ELEMENT_ABSENT)
MAX_QUESTION_CHARACTERS = 300
MAX_RULE_CODES = 20
FLAGGED, MET, NOT_APPLICABLE, NOT_CHECKED = "flagged", "met", "not_applicable", "not_checked"
ANSWERS = (FLAGGED, MET, NOT_APPLICABLE)
NOTE_RULE_STATUSES = (FLAGGED, NOT_CHECKED, MET, NOT_APPLICABLE)
OUTSIDE_RECORDS, INCOMPLETE, NOT_SENT = "outside_records", "incomplete", "not_sent"
UNMAPPED_REASONS = (OUTSIDE_RECORDS,)
EARLIER_REASONS = ("not_recorded", "no_check")
DRAFT_REASONS = (*UNMAPPED_REASONS, INCOMPLETE, NOT_SENT, *EARLIER_REASONS)
MIN_COMBINED, MAX_COMBINED = 2, 5
RULE_ID_LENGTH = 36
REQUIRED_PARAMS = {
    CUSTOM: frozenset({"question"}),
    REQUIRED_ELEMENT_ABSENT: frozenset({"element"}),
    BILLED_CODE_IN: frozenset({"codes"}),
    ALL_OF: frozenset({"rule_ids"}),
}
OPTIONAL_PARAMS = {CUSTOM: frozenset({"codes"})}


@dataclass(frozen=True)
class NoteFacts:
    billed_codes: frozenset[str]
    elements: ElementCheck
    answers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RuleSpec:
    id: str
    kind: str
    params: Mapping[str, Any]


def checked_params(kind: str, params: Mapping[str, Any]) -> dict[str, Any]:
    if kind not in RULE_KINDS:
        raise ValueError(f"{kind!r} is not a kind of project rule")
    required, optional = REQUIRED_PARAMS[kind], OPTIONAL_PARAMS.get(kind, frozenset())
    if set(params) - required - optional or required - set(params):
        raise ValueError(f"a {kind} rule takes {sorted(required | optional)}")
    if kind == CUSTOM:
        return {"question": _question(params["question"]), "codes": _codes(params.get("codes", []), least=0)}
    if kind == BILLED_CODE_IN:
        return {"codes": _codes(params["codes"], least=1)}
    if kind == REQUIRED_ELEMENT_ABSENT:
        return {"element": _element(params["element"])}
    return {"rule_ids": _rule_ids(params["rule_ids"])}


def rule_part_ids(rule: RuleSpec) -> list[str]:
    return list(rule.params["rule_ids"]) if rule.kind == ALL_OF else []


def in_code_scope(rule: RuleSpec, billed_codes: Collection[str]) -> bool:
    scope = set(rule.params.get("codes") or ())
    return not scope or not scope.isdisjoint(billed_codes)


def rule_status(rule: RuleSpec, facts: NoteFacts, live: Mapping[str, RuleSpec]) -> str:
    if rule.kind != ALL_OF:
        return _part_status(rule, facts)
    parts = [live.get(rule_id) for rule_id in rule_part_ids(rule)]
    if not parts or any(part is None or part.kind == ALL_OF for part in parts):
        return NOT_CHECKED
    return _combined([_part_status(part, facts) for part in parts if part is not None])


def shown_status(rule: RuleSpec, facts: NoteFacts | None, live: Mapping[str, RuleSpec], *, hit: bool) -> str:
    if facts is None:
        return NOT_CHECKED
    if hit:
        return FLAGGED
    status = rule_status(rule, facts, live)
    return NOT_CHECKED if status == FLAGGED else status


def hit_rule_ids(approved: Sequence[RuleSpec], facts: NoteFacts, live: Mapping[str, RuleSpec]) -> list[str]:
    return [rule.id for rule in approved if rule_status(rule, facts, live) == FLAGGED]


def unchecked_rule_ids(rules: Sequence[RuleSpec], facts: NoteFacts, live: Mapping[str, RuleSpec]) -> list[str]:
    return [rule.id for rule in rules if rule_status(rule, facts, live) == NOT_CHECKED]


def _part_status(rule: RuleSpec, facts: NoteFacts) -> str:
    if rule.kind == CUSTOM:
        return _answered(rule, facts)
    if rule.kind == REQUIRED_ELEMENT_ABSENT:
        return _element_status(rule.params["element"], facts.elements)
    if rule.kind == BILLED_CODE_IN:
        return FLAGGED if facts.billed_codes & set(rule.params["codes"]) else MET
    return NOT_CHECKED


def _answered(rule: RuleSpec, facts: NoteFacts) -> str:
    if not in_code_scope(rule, facts.billed_codes):
        return NOT_APPLICABLE
    answer = facts.answers.get(rule.id)
    return answer if answer in ANSWERS else NOT_CHECKED


def _element_status(element: str, elements: ElementCheck) -> str:
    if element in elements.absent:
        return FLAGGED
    return MET if element in elements.checked else NOT_CHECKED


def _combined(statuses: Sequence[str]) -> str:
    if all(status == FLAGGED for status in statuses):
        return FLAGGED
    if NOT_APPLICABLE in statuses:
        return NOT_APPLICABLE
    return MET if MET in statuses else NOT_CHECKED


def _question(value: Any) -> str:
    words = " ".join(value.split()) if isinstance(value, str) else ""
    if not 0 < len(words) <= MAX_QUESTION_CHARACTERS:
        raise ValueError(f"a question has 1 to {MAX_QUESTION_CHARACTERS} characters")
    return words


def _listed(value: Any, *, most: int, least: int) -> list[Any]:
    if not isinstance(value, list | tuple) or not least <= len(value) <= most:
        raise ValueError(f"choose {least} to {most}")
    return list(dict.fromkeys(value))


def _codes(value: Any, *, least: int) -> list[str]:
    listed = _listed(value, most=MAX_RULE_CODES, least=least)
    codes = [code.strip().upper() if isinstance(code, str) else "" for code in listed]
    unknown = [str(raw) for raw, code in zip(listed, codes, strict=True) if not _is_rule_code(code)]
    if unknown:
        raise ValueError(f"not billed CPT or HCPCS codes: {', '.join(unknown)}")
    return sorted(set(codes))


def _is_rule_code(code: str) -> bool:
    return is_known_cpt(code) or code_standing(code, None).confirmed


def _element(value: Any) -> str:
    if value not in REQUIRED_ELEMENTS:
        raise ValueError(f"{value!r} is not a required element Bodha checks")
    return value


def _rule_ids(value: Any) -> list[str]:
    ids = _listed(value, most=MAX_COMBINED, least=MIN_COMBINED)
    if any(not isinstance(rule_id, str) or not 0 < len(rule_id) <= RULE_ID_LENGTH for rule_id in ids):
        raise ValueError("a combined rule names other rules of the project")
    if len(ids) < MIN_COMBINED:
        raise ValueError(f"a combined rule joins {MIN_COMBINED} to {MAX_COMBINED} rules")
    return ids
