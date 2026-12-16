from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.ai.contracts import EmReview
from app.codes.em import compare_em, em_position, lower_em, step_up
from app.codes.mdm import ELEMENTS
from app.codes.payer_rules import COMPLEXITY_ADD_ON
from app.codes.prolonged import PROLONGED_CODES
from app.codes.rule_sources import mdm_rule, rule_source
from app.services.billed_code_checks import UNCONFIRMED_CODE_TITLE, UNPRICED_TITLE
from app.services.em_evidence import EvidenceCount
from app.services.finding import VISIT_KIND, Finding
from app.services.level_card import level_gaps

__all__ = ["WHY_KINDS", "finding_why", "visit_why", "with_why"]

WHY_KINDS = (VISIT_KIND, "diagnosis", "modifier", "code_review")
NURSING_FAMILY_PREFIX = "nursing"
RISK_SUMMARY_KEY = "hcc"
SUSPECTED_PREFIX = "hcc:"
ADD_ON_PREFIX = "addon:"
LISTED_PREFIX = "listed:"
BILLED_PREFIX = "cpt:"
UNCERTAIN_STATUS = "suspected"
SUPPORTED_STATUS = "supported"
CODE_SET_RULES = {UNCONFIRMED_CODE_TITLE: "cpt.code_set", UNPRICED_TITLE: "cpt.fee_schedule"}
TELEHEALTH_MODIFIERS = ("95", "93")
DISTINCT_MODIFIERS = ("59", "XE", "XP", "XS", "XU")
NOT_REACHED = "Above what the verified evidence supports"
BELOW = "Below what the verified evidence supports"
OTHER_FAMILY = "A different family of visit codes from the one the note supports"
ABOVE_READING = "Within the verified evidence, but above the reading of the note"
UNCONFIRMED_NEEDS = (
    "an assessment of each problem addressed that evaluates or treats it at this visit, or a total time statement "
    "for the date of service"
)
MEAT_NEEDS = "an assessment of this condition with its monitoring, evaluation or treatment at this visit"
RAIL_WHY = {
    "mdm": "Above what the verified decision making supports",
    "time": "Above what the verified total time supports",
    "code_review": "The billed-code review found it above the documentation",
}
BLOCKED_WHY = {
    "critical_audit_risk": "Not suggested while the note has a critical audit risk",
    "time_only": "Not suggested on time alone",
}
CAPPED_WHY = "Not suggested more than one level above the billed code"


def visit_why(
    count: EvidenceCount, em: EmReview, *, level: dict[str, Any], billed: str | None, action: str, gaps: list[Any]
) -> dict[str, Any]:
    return {
        "rules": [rule_source(rule).as_json() for rule in _visit_rules(count, em, level)],
        "quotes": list(count.quotes()),
        "alternatives": _visit_alternatives(em, level, billed),
        "would_change": _visit_changes(count, level.get("code"), action, gaps),
    }


def with_why(findings: list[Finding]) -> list[Finding]:
    return [_explained(item) for item in findings]


def finding_why(finding: Finding) -> dict[str, Any] | None:
    rules = _rules_for(finding)
    if not rules:
        return None
    return {
        "rules": [rule_source(rule).as_json() for rule in rules],
        "quotes": list(finding.evidence),
        "alternatives": _alternatives(finding),
        "would_change": _changes(finding),
    }


def _explained(finding: Finding) -> Finding:
    if finding.kind not in WHY_KINDS or "why" in finding.detail:
        return finding
    why = finding_why(finding)
    return replace(finding, detail={**finding.detail, "why": why}) if why else finding


def _visit_rules(count: EvidenceCount, em: EmReview, level: dict[str, Any]) -> list[str]:
    shown = {element: count.level_of(element) for element in ELEMENTS} if count.mdm else {}
    rules = [mdm_rule(element, level) for element, level in shown.items() if level]
    rules.append("mdm.two_of_three")
    if count.minutes is not None:
        rules.append("em.time")
    position = em_position(em.code)
    if position is not None and position[0].id.startswith(NURSING_FAMILY_PREFIX):
        rules.append("em.nursing_facility")
    if level.get("blocked") == "critical_audit_risk":
        rules.append("em.medical_necessity")
    return [*rules, "em.guide"]


def _visit_alternatives(em: EmReview, level: dict[str, Any], billed: str | None) -> list[dict[str, str]]:
    final = level.get("code")
    blocked = BLOCKED_WHY.get(level.get("blocked") or "", CAPPED_WHY)
    reading_capped = final == em.code and level.get("rail") is None
    within = level.get("evidence") if reading_capped else None
    candidates = (
        (billed, _relative(final, billed, within)),
        (level.get("target"), blocked),
        (em.code, RAIL_WHY.get(level.get("rail") or "") or _relative(final, em.code)),
        (em.alternative_code, _relative(final, em.alternative_code, within)),
    )
    seen: set[str | None] = {final}
    found: list[dict[str, str]] = []
    for code, why in candidates:
        if code and code not in seen:
            seen.add(code)
            found.append({"code": code, "why": why})
    return found


def _relative(final: str | None, other: str | None, within: str | None = None) -> str:
    if final is None or other is None:
        return NOT_REACHED
    direction = compare_em(final, other).direction
    if direction == "replace":
        return OTHER_FAMILY
    if direction == "raise" and within is not None and lower_em(within, other) == other:
        return ABOVE_READING
    return BELOW if direction == "lower" else NOT_REACHED


def _visit_changes(count: EvidenceCount, code: str | None, action: str, gaps: list[Any]) -> list[str]:
    if action == "review":
        return [UNCONFIRMED_NEEDS]
    options = gaps if action == "lower" else level_gaps(count, step_up(code) if code else None)
    return [" and ".join(option["needs"]) for option in options]


def _rules_for(finding: Finding) -> list[str]:
    if finding.kind == "diagnosis":
        return _diagnosis_rules(finding)
    if finding.kind == "modifier":
        return _modifier_rules(str(finding.detail.get("modifier") or ""))
    if finding.kind == "code_review":
        return _code_rules(finding)
    return []


def _diagnosis_rules(finding: Finding) -> list[str]:
    if finding.key == RISK_SUMMARY_KEY:
        return []
    if finding.action == "review":
        return ["icd.release"]
    if finding.action == "replace":
        return ["icd.specificity"]
    if finding.action == "ask" and finding.detail.get("status") == UNCERTAIN_STATUS:
        return ["icd.uncertain"]
    if _asked_for_unverified_meat(finding):
        return ["icd.coexisting"]
    if finding.action == "ask" and not finding.key.startswith(SUSPECTED_PREFIX):
        return ["icd.specificity"]
    return ["icd.coexisting"]


def _asked_for_unverified_meat(finding: Finding) -> bool:
    return finding.action == "ask" and finding.detail.get("status") == SUPPORTED_STATUS


def _modifier_rules(modifier: str) -> list[str]:
    if modifier == "25":
        return ["modifier.25"]
    if modifier in TELEHEALTH_MODIFIERS:
        return ["modifier.telehealth"]
    return ["modifier.distinct"] if modifier in DISTINCT_MODIFIERS else []


def _code_rules(finding: Finding) -> list[str]:
    code = finding.code_after or finding.code_before or str(finding.detail.get("code") or "")
    if finding.key.startswith(LISTED_PREFIX):
        return ["practice.listed", "addon.documented"]
    if code in PROLONGED_CODES:
        return ["addon.prolonged"]
    if code == COMPLEXITY_ADD_ON:
        return ["addon.complexity"]
    if finding.key.startswith(ADD_ON_PREFIX):
        return ["addon.documented"]
    if finding.title in CODE_SET_RULES:
        return [CODE_SET_RULES[finding.title]]
    return ["cpt.bundling"] if finding.key.startswith(BILLED_PREFIX) else []


def _alternatives(finding: Finding) -> list[dict[str, str]]:
    if finding.action not in ("replace", "remove") or not finding.code_before:
        return []
    return [{"code": finding.code_before, "why": finding.reasoning}]


def _changes(finding: Finding) -> list[str]:
    if finding.kind != "diagnosis":
        return []
    if finding.action == "remove" or _asked_for_unverified_meat(finding):
        return [MEAT_NEEDS]
    suggestion = str(finding.detail.get("suggestion") or "").strip()
    return [suggestion] if suggestion and finding.action == "ask" else []
