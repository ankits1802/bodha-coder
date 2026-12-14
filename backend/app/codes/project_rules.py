from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.codes.billing_codes import parse_code_list

__all__ = [
    "ALL_OF",
    "BILLED_CODE_IN",
    "EXAM_SYSTEMS",
    "EXAM_SYSTEMS_BELOW",
    "EXAM_VITALS_ONLY",
    "MAX_COMBINED",
    "MAX_EXAM_SYSTEMS",
    "MAX_RULE_CODES",
    "REQUIRED_ELEMENTS",
    "REQUIRED_ELEMENT_ABSENT",
    "ROS_MINIMAL",
    "RULE_ID_LENGTH",
    "RULE_KINDS",
    "UNMAPPED_REASONS",
    "DocumentationFacts",
    "NoteFacts",
    "RuleSpec",
    "absent_elements",
    "checked_params",
    "hit_rule_ids",
    "rule_holds",
]

ROS_MINIMAL = "ros_minimal"
EXAM_SYSTEMS_BELOW = "exam_systems_below"
EXAM_VITALS_ONLY = "exam_vitals_only"
BILLED_CODE_IN = "billed_code_in"
REQUIRED_ELEMENT_ABSENT = "required_element_absent"
ALL_OF = "all_of"
RULE_KINDS = (ROS_MINIMAL, EXAM_SYSTEMS_BELOW, EXAM_VITALS_ONLY, BILLED_CODE_IN, REQUIRED_ELEMENT_ABSENT, ALL_OF)
EXAM_SYSTEMS = (
    "constitutional",
    "eyes",
    "ears_nose_mouth_throat",
    "cardiovascular",
    "respiratory",
    "gastrointestinal",
    "genitourinary",
    "musculoskeletal",
    "skin",
    "neurological",
    "psychiatric",
    "hematologic_lymphatic_immunologic",
)
MAX_EXAM_SYSTEMS = len(EXAM_SYSTEMS)
REQUIRED_ELEMENTS = {
    "chief_complaint": "chief complaint",
    "history_of_present_illness": "history of present illness",
    "interval_history": "interval history",
    "review_of_systems": "review of systems",
    "vital_signs": "vital signs",
    "physical_examination": "physical examination",
    "assessment": "assessment",
    "plan": "plan",
    "medications": "medications",
    "allergies": "allergies",
    "follow_up": "follow-up",
    "signature": "signature",
}
MAX_RULE_CODES = 20
UNMAPPED_REASONS = ("not_recorded", "outside_records")
MIN_COMBINED, MAX_COMBINED = 2, 5
RULE_ID_LENGTH = 36
SYSTEM_SEPARATORS = re.compile(r"[^a-z0-9]+")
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
    def exam_count(self) -> int: ...

    @property
    def vitals_only_systems(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class NoteFacts:
    documentation: DocumentationFacts | None
    billed_codes: frozenset[str]
    absent_elements: tuple[str, ...]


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


def absent_elements(required: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    return tuple(
        " ".join(str(row.get("element") or "").lower().split())
        for row in required
        if isinstance(row, Mapping) and row.get("present") is False and row.get("element")
    )


def rule_holds(rule: RuleSpec, facts: NoteFacts, rules: Mapping[str, RuleSpec]) -> bool:
    if rule.kind == ALL_OF:
        parts = [rules.get(rule_id) for rule_id in rule.params["rule_ids"]]
        return all(part is not None and part.kind != ALL_OF and _holds(part, facts) for part in parts)
    return _holds(rule, facts)


def hit_rule_ids(rules: Sequence[RuleSpec], facts: NoteFacts, every: Mapping[str, RuleSpec]) -> list[str]:
    return [rule.id for rule in rules if rule_holds(rule, facts, every)]


def _holds(rule: RuleSpec, facts: NoteFacts) -> bool:
    if rule.kind == BILLED_CODE_IN:
        return bool(facts.billed_codes & set(rule.params["codes"]))
    if rule.kind == REQUIRED_ELEMENT_ABSENT:
        phrase = REQUIRED_ELEMENTS[rule.params["element"]]
        return any(phrase in element for element in facts.absent_elements)
    documentation = facts.documentation
    if documentation is None:
        return False
    if rule.kind == ROS_MINIMAL:
        return documentation.ros_minimal
    if rule.kind == EXAM_SYSTEMS_BELOW:
        return documentation.exam_count < rule.params["count"]
    if rule.kind == EXAM_VITALS_ONLY:
        found = {_system_key(system) for system in documentation.vitals_only_systems}
        return bool(found & set(rule.params["systems"]))
    return False


def _system_key(name: str) -> str:
    return SYSTEM_SEPARATORS.sub("_", name.lower()).strip("_")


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
