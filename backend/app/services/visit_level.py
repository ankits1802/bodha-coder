from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from app.ai.audit import AuditChecklistOutput, with_medical_necessity_risk
from app.ai.contracts import CodeReview, CodeVerdict, DiagnosisFinding, EmReview
from app.codes.billing_codes import Code
from app.codes.em import (
    code_by_mdm,
    code_by_time,
    compare_em,
    describe_em,
    em_position,
    higher_em,
    is_em_code,
    lower_em,
    step_up,
)
from app.codes.mdm import ELEMENT_NAMES, ELEMENTS
from app.services.em_evidence import EvidenceCount, count_evidence, counted_labels
from app.services.finding import LEVEL_UNREAD, SEVERE_AUDIT, UNREAD_LEVEL_TITLE, VISIT_KIND, Finding
from app.services.finding_why import visit_why
from app.services.level_card import TIME_ELEMENT, level_gaps, level_rows, verdict_for
from app.services.level_tables import LevelBasis, checklist_marks, level_recommendation

__all__ = [
    "BLOCKED_AUDIT",
    "BLOCKED_TIME",
    "LEAD_DIRECTIONS",
    "NO_EVIDENCE",
    "RAIL_CODE_REVIEW",
    "RAIL_MDM",
    "RAIL_TIME",
    "UNCONFIRMED_TITLE",
    "UNREAD_LEVEL_REASONING",
    "SupportedLevel",
    "billed_visit",
    "em_finding",
    "has_critical_risk",
    "supported_level",
    "unread_visit",
    "visit_reasoning",
]

LEAD_DIRECTIONS = ("lower", "raise", "replace")
KEEPING_ACTIONS = ("keep", "not_applicable", "raise")
UNCONFIRMED_TITLE = "Visit level could not be confirmed"
UNREAD_LEVEL_REASONING = "Bodha could not read the visit level. Read it again or keep the billed level with a reason."
NO_EVIDENCE = "the note has no problem with a verified assessment and no verified total time on the date of service."
RAIL_MDM = "mdm"
RAIL_TIME = "time"
RAIL_CODE_REVIEW = "code_review"
BLOCKED_AUDIT = "critical_audit_risk"
BLOCKED_TIME = "time_only"
TIME_BASIS = "Time"
MDM_BASIS = "MDM"
NOTHING_COUNTED = "nothing counted"
READING_CAP = "the reading of the note gives {code} and its verified evidence reaches {evidence}; the lower one stands."


@dataclass(frozen=True)
class SupportedLevel:
    code: str | None
    by_mdm: str | None
    by_time: str | None
    rail: str | None = None
    raise_blocked: str | None = None
    raise_target: str | None = None
    capped: bool = False


def billed_visit(billed: tuple[Code, ...]) -> str | None:
    return next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)


def has_critical_risk(audit: AuditChecklistOutput | None) -> bool:
    if audit is None:
        return False
    return any(risk.severity in SEVERE_AUDIT for risk in with_medical_necessity_risk(audit).riskAreas)


def supported_level(
    em: EmReview, count: EvidenceCount, billed_em: str | None, verdict: CodeVerdict | None, *, critical: bool
) -> SupportedLevel:
    position = em_position(em.code)
    if position is None:
        return SupportedLevel(None, None, None)
    family = position[0]
    by_mdm = code_by_mdm(family, count.mdm) if count.mdm else None
    minutes = count.minutes
    by_time = code_by_time(family, minutes, service_date=count.service_date) if minutes is not None else None
    evidence = higher_em(by_mdm, by_time)
    if evidence is None:
        return SupportedLevel(None, by_mdm, by_time)
    code = lower_em(em.code, evidence)
    rail = None if code == em.code else (RAIL_TIME if by_time == code and by_mdm != code else RAIL_MDM)
    reviewed = _reviewed_lower(verdict, billed_em)
    if reviewed is not None and lower_em(code, reviewed) != code:
        code, rail = reviewed, RAIL_CODE_REVIEW
    return _within_raise_rules(SupportedLevel(code, by_mdm, by_time, rail), billed_em, critical=critical)


def em_finding(
    em: EmReview,
    billed: tuple[Code, ...],
    review: CodeReview | None = None,
    *,
    audit: AuditChecklistOutput | None = None,
    templated_time: bool = False,
    diagnoses: Sequence[DiagnosisFinding] = (),
    conventions: bool = True,
    service_date: date | None = None,
) -> Finding:
    billed_em = billed_visit(billed)
    verdict = _billed_verdict(review, billed_em)
    count = count_evidence(
        em, templated_time=templated_time, diagnoses=diagnoses, conventions=conventions, service_date=service_date
    )
    level = supported_level(em, count, billed_em, verdict, critical=has_critical_risk(audit))
    action = compare_em(billed_em, level.code).direction if level.code and is_em_code(em.code) else "review"
    because = _because(level, count, em, verdict) if action != "review" else _unconfirmed_because(em, review)
    detail = _detail(em, count, level, billed_em, action)
    detail = _with_tables(detail, count, level, billed=billed_em, action=action, conventions=conventions)
    title = describe_em(level.code) if level.code and action != "review" else UNCONFIRMED_TITLE
    reasoning = visit_reasoning(billed_em, level.code, action, because)
    evidence = count.quotes()
    default = "keep" if action in KEEPING_ACTIONS else "accept"
    code_after = level.code if action != "review" else None
    return Finding(
        VISIT_KIND, VISIT_KIND, action, title or "", reasoning, billed_em, code_after, evidence, None, detail, default
    )


def unread_visit(billed: tuple[Code, ...]) -> Finding:
    return Finding(
        VISIT_KIND,
        VISIT_KIND,
        "review",
        UNREAD_LEVEL_TITLE,
        UNREAD_LEVEL_REASONING,
        code_before=billed_visit(billed),
        detail={LEVEL_UNREAD: True},
    )


def visit_reasoning(billed: str | None, supported: str | None, direction: str, because: str) -> str:
    if not billed or not supported or direction not in LEAD_DIRECTIONS or not because:
        return _sentence(because)
    return f"Billed {billed}; the note supports {supported} because {_clause(because)}"


def _detail(
    em: EmReview, count: EvidenceCount, level: SupportedLevel, billed: str | None, action: str
) -> dict[str, Any]:
    comparison = compare_em(billed, level.code)
    alternative = _alternative(em.alternative_code, level.code)
    gaps = level_gaps(count, billed) if action == "lower" else []
    basis = _basis(em, level)
    return {
        "family": comparison.family,
        "level_difference": comparison.level_difference,
        "basis": basis,
        "mdm_level": count.mdm,
        "mdm_elements": _elements(count),
        "time_minutes": count.minutes,
        "next_level_needs": em.next_level_needs,
        "alternative_code": alternative,
        "alternative_reason": em.alternative_reason if alternative else None,
        "model_code": em.code,
        "rail": level.rail,
        "verdict": verdict_for(action),
        "levels": level_rows(count, billed or level.code, timed=basis == TIME_BASIS),
        "gaps": gaps,
        "evidence_items": [item.as_json() for item in count.items],
        "unverified": [item.model_dump() for item in em.unverified],
        "raise_blocked": level.raise_blocked,
        "raise_target": level.raise_target,
        "raise_capped": level.capped,
        "why": visit_why(count, em, level=_why_facts(level), billed=billed, action=action, gaps=gaps),
    }


def _with_tables(
    detail: dict[str, Any],
    count: EvidenceCount,
    level: SupportedLevel,
    *,
    billed: str | None,
    action: str,
    conventions: bool,
) -> dict[str, Any]:
    supported = level.code if action != "review" else None
    target = billed if action == "lower" else step_up(level.code) if level.code else None
    timed = [" and ".join(gap["needs"]) for gap in level_gaps(count, target) if gap["elements"] == [TIME_ELEMENT]]
    basis = LevelBasis(conventions, detail["basis"] == TIME_BASIS, timed[0] if timed else None)
    recommendation = level_recommendation(count, supported, target, basis)
    changes = [recommendation] if recommendation else detail["why"]["would_change"]
    why = {**detail["why"], "would_change": changes}
    return {**detail, "recommendation": recommendation, "checklist": checklist_marks(count), "why": why}


def _why_facts(level: SupportedLevel) -> dict[str, Any]:
    return {
        "code": level.code,
        "rail": level.rail,
        "blocked": level.raise_blocked,
        "target": level.raise_target,
        "evidence": higher_em(level.by_mdm, level.by_time),
    }


def _within_raise_rules(level: SupportedLevel, billed_em: str | None, *, critical: bool) -> SupportedLevel:
    if billed_em is None or level.code is None or compare_em(billed_em, level.code).direction != "raise":
        return level
    if critical:
        return replace(level, code=billed_em, raise_blocked=BLOCKED_AUDIT, raise_target=level.code)
    target = lower_em(level.code, level.by_mdm) if level.by_mdm else None
    if target is None or compare_em(billed_em, target).direction != "raise":
        return replace(level, code=billed_em, raise_blocked=BLOCKED_TIME, raise_target=level.code)
    one_up = step_up(billed_em) or target
    capped = lower_em(target, one_up) != target
    final = one_up if capped else target
    blocked = BLOCKED_TIME if target != level.code and not capped else None
    target_shown = level.code if final != level.code else None
    return replace(level, code=final, capped=capped, raise_blocked=blocked, raise_target=target_shown)


def _basis(em: EmReview, level: SupportedLevel) -> str:
    if level.code is None or level.by_time is None or lower_em(level.code, level.by_time) != level.code:
        return MDM_BASIS
    by_mdm_reaches = level.by_mdm is not None and lower_em(level.code, level.by_mdm) == level.code
    return TIME_BASIS if em.basis == TIME_BASIS or not by_mdm_reaches else MDM_BASIS


def _elements(count: EvidenceCount) -> dict[str, Any] | None:
    if count.mdm is None:
        return None
    return {
        element: {"level": count.level_of(element), "reason": ", ".join(counted_labels(count.items, element))}
        for element in ELEMENTS
    }


def _because(level: SupportedLevel, count: EvidenceCount, em: EmReview, verdict: CodeVerdict | None) -> str:
    if level.rail == RAIL_CODE_REVIEW and verdict is not None:
        return verdict.reason
    evidence = higher_em(level.by_mdm, level.by_time)
    if level.rail is None and level.code == em.code and evidence is not None and evidence != level.code:
        return READING_CAP.format(code=level.code, evidence=evidence)
    if level.code == level.by_time and level.by_mdm != level.code:
        return f"the documented total time of {count.minutes} minutes supports {level.code}."
    parts = [
        f"{ELEMENT_NAMES[element]}: {count.level_of(element)} "
        f"({', '.join(counted_labels(count.items, element)) or NOTHING_COUNTED})."
        for element in ELEMENTS
    ]
    return f"the verified decision making is {count.mdm} (2 of 3 elements). " + " ".join(parts)


def _unconfirmed_because(em: EmReview, review: CodeReview | None) -> str:
    if not is_em_code(em.code):
        return em.justification or (review.em_reason if review else "")
    return NO_EVIDENCE


def _reviewed_lower(verdict: CodeVerdict | None, billed_em: str | None) -> str | None:
    if verdict is None or billed_em is None or verdict.verdict != "lower" or not verdict.suggested_code:
        return None
    suggested = verdict.suggested_code.strip().upper()
    return suggested if lower_em(billed_em, suggested) == suggested and suggested != billed_em else None


def _billed_verdict(review: CodeReview | None, billed_em: str | None) -> CodeVerdict | None:
    if review is None or billed_em is None:
        return None
    return next((item for item in review.items if item.code.strip().upper() == billed_em.upper()), None)


def _alternative(alternative: str | None, supported: str | None) -> str | None:
    if not alternative or not supported or alternative == supported:
        return None
    alternative_at, supported_at = em_position(alternative), em_position(supported)
    if alternative_at and supported_at and alternative_at[0].id == supported_at[0].id:
        return alternative if alternative_at[1] < supported_at[1] else None
    return alternative


def _sentence(text: str) -> str:
    stripped = text.strip()
    return stripped[0].upper() + stripped[1:] if stripped else stripped


def _clause(text: str) -> str:
    stripped = text.strip()
    if len(stripped) > 1 and stripped[0].isupper() and stripped[1].islower():
        return stripped[0].lower() + stripped[1:]
    return stripped
