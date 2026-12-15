from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.codes.billing_codes import parse_code_list
from app.codes.documentation import EXAM_SYSTEMS
from app.codes.required_elements import REQUIRED_ELEMENTS, ElementCheck, element_check

__all__ = [
    "ALL_OF",
    "BILLED_CODE_IN",
    "DRAFT_REASONS",
    "EXAM_SYSTEMS",
    "EXAM_SYSTEMS_BELOW",
    "EXAM_VITALS_ONLY",
    "INCOMPLETE",
    "MAX_COMBINED",
    "MAX_EXAM_SYSTEMS",
    "MAX_RULE_CODES",
    "MIN_COMBINED",
    "NOT_SENT",
    "REQUIRED_ELEMENTS",
    "REQUIRED_ELEMENT_ABSENT",
    "ROS_MINIMAL",
    "RULE_ID_LENGTH",
    "RULE_KINDS",
    "NO_CHECK",
    "UNMAPPED_REASONS",
    "DocumentationFacts",
    "ElementCheck",
    "NoteFacts",
    "RuleSpec",
    "checked_params",
    "element_check",
    "hit_rule_ids",
    "rule_holds",
    "rule_part_ids",
    "unchecked_rule_ids",
]

ROS_MINIMAL = "ros_minimal"
EXAM_SYSTEMS_BELOW = "exam_systems_below"
EXAM_VITALS_ONLY = "exam_vitals_only"
BILLED_CODE_IN = "billed_code_in"
REQUIRED_ELEMENT_ABSENT = "required_element_absent"
ALL_OF = "all_of"
RULE_KINDS = (ROS_MINIMAL, EXAM_SYSTEMS_BELOW, EXAM_VITALS_ONLY, BILLED_CODE_IN, REQUIRED_ELEMENT_ABSENT, ALL_OF)
MAX_EXAM_SYSTEMS = len(EXAM_SYSTEMS)
MAX_RULE_CODES = 20
NO_CHECK, INCOMPLETE, NOT_SENT = "no_check", "incomplete", "not_sent"
UNMAPPED_REASONS = ("not_recorded", "outside_records", NO_CHECK)
DRAFT_REASONS = (*UNMAPPED_REASONS, INCOMPLETE, NOT_SENT)
MIN_COMBINED, MAX_COMBINED = 2, 5
RULE_ID_LENGTH = 36
PARAM_NAMES = {
    ROS_MINIMAL: frozenset(),
    EXAM_SYSTEMS_BELOW: frozenset({"count"}),
    EXAM_VITALS_ONLY: frozenset({"systems"}),
    BILLED_CODE_IN: frozenset({"codes"}),
    REQUIRED_ELEMENT_ABSENT: frozenset({"element"}),
    ALL_OF: frozenset({"rule_ids"}),
}


class DocumentationFacts(Protocol):
    @property
    def ros_minimal(self) -> bool: ...

    @property
    def exam_count(self) -> int | None: ...

    @property
    def vitals_only_systems(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class NoteFacts:
    documentation: DocumentationFacts | None
    billed_codes: frozenset[str]
    elements: ElementCheck


@dataclass(frozen=True)
class RuleSpec:
    id: str
    kind: str
    params: Mapping[str, Any]


def checked_params(kind: str, params: Mapping[str, Any]) -> dict[str, Any]:
    if kind not in RULE_KINDS:
        raise ValueError(f"{kind!r} is not a kind of project rule")
    unknown = set(params) - PARAM_NAMES[kind]
    missing = PARAM_NAMES[kind] - set(params)
    if unknown or missing:
        raise ValueError(f"a {kind} rule takes {sorted(PARAM_NAMES[kind]) or 'no settings'}")
    if kind == EXAM_SYSTEMS_BELOW:
        return {"count": _count(params["count"])}
    if kind == EXAM_VITALS_ONLY:
        return {"systems": _systems(params["systems"])}
    if kind == BILLED_CODE_IN:
        return {"codes": _codes(params["codes"])}
    if kind == REQUIRED_ELEMENT_ABSENT:
        return {"element": _element(params["element"])}
    if kind == ALL_OF:
        return {"rule_ids": _rule_ids(params["rule_ids"])}
    return {}


def rule_part_ids(rule: RuleSpec) -> list[str]:
    return list(rule.params["rule_ids"]) if rule.kind == ALL_OF else []


def rule_holds(rule: RuleSpec, facts: NoteFacts, live: Mapping[str, RuleSpec]) -> bool:
    if rule.kind != ALL_OF:
        return _holds(rule, facts)
    parts = [live.get(rule_id) for rule_id in rule_part_ids(rule)]
    return all(part is not None and part.kind != ALL_OF and _holds(part, facts) for part in parts)


def hit_rule_ids(approved: Sequence[RuleSpec], facts: NoteFacts, live: Mapping[str, RuleSpec]) -> list[str]:
    return [rule.id for rule in approved if rule_holds(rule, facts, live)]


def unchecked_rule_ids(rules: Sequence[RuleSpec], elements: ElementCheck, live: Mapping[str, RuleSpec]) -> list[str]:
    return [rule.id for rule in rules if _unchecked(rule, elements, live)]


def _unchecked(rule: RuleSpec, elements: ElementCheck, live: Mapping[str, RuleSpec]) -> bool:
    if rule.kind == REQUIRED_ELEMENT_ABSENT:
        return rule.params["element"] not in elements.checked
    parts = [live.get(rule_id) for rule_id in rule_part_ids(rule)]
    return any(part is not None and part.kind != ALL_OF and _unchecked(part, elements, live) for part in parts)


def _holds(rule: RuleSpec, facts: NoteFacts) -> bool:
    if rule.kind == BILLED_CODE_IN:
        return bool(facts.billed_codes & set(rule.params["codes"]))
    if rule.kind == REQUIRED_ELEMENT_ABSENT:
        return rule.params["element"] in facts.elements.absent
    documentation = facts.documentation
    if documentation is None:
        return False
    if rule.kind == ROS_MINIMAL:
        return documentation.ros_minimal
    if rule.kind == EXAM_SYSTEMS_BELOW:
        count = documentation.exam_count
        return count is not None and count < rule.params["count"]
    if rule.kind == EXAM_VITALS_ONLY:
        return bool(set(documentation.vitals_only_systems) & set(rule.params["systems"]))
    return False


def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_EXAM_SYSTEMS:
        raise ValueError(f"the number of exam systems must be 1 to {MAX_EXAM_SYSTEMS}")
    return value


def _listed(value: Any, *, most: int, least: int = 1) -> list[Any]:
    if not isinstance(value, list | tuple) or not least <= len(value) <= most:
        raise ValueError(f"choose {least} to {most}")
    return list(dict.fromkeys(value))


def _systems(value: Any) -> list[str]:
    systems = _listed(value, most=MAX_EXAM_SYSTEMS)
    unknown = [system for system in systems if system not in EXAM_SYSTEMS]
    if unknown:
        raise ValueError(f"not exam systems Bodha knows: {', '.join(map(str, unknown))}")
    return [system for system in EXAM_SYSTEMS if system in systems]


def _codes(value: Any) -> list[str]:
    listed = _listed(value, most=MAX_RULE_CODES)
    parsed = parse_code_list(", ".join(str(code) for code in listed))
    if parsed.invalid or any(code.type != "CPT" for code in parsed.codes):
        raise ValueError(f"not billed CPT or HCPCS codes: {', '.join(map(str, listed))}")
    return sorted({code.code for code in parsed.codes})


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
