from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.ai.contracts import CodeReview, CodeVerdict, DiagnosisFinding, EmReview, ReviewReport
from app.codes.billing_codes import Code, is_known_cpt
from app.codes.em import compare_em, describe_em, em_position, is_em_code
from app.codes.hcc import hcc_model_for
from app.codes.icd import IcdRelease, format_icd
from app.codes.prolonged import VisitTime
from app.services import code_additions as additions
from app.services.em_support import LEAD_DIRECTIONS, supported_visit, visit_reasoning
from app.services.finding import Finding
from app.services.risk_adjustment import risk_adjustment_findings
from app.services.routing import choices_for, claim

__all__ = [
    "Finding",
    "audit_findings",
    "build_findings",
    "cdi_findings",
    "cpt_findings",
    "diagnosis_findings",
    "em_finding",
    "mips_findings",
    "suggested_claim",
    "visit_findings",
]

MIPS_DETAIL_KEYS = (
    "macro",
    "status",
    "reportingCodes",
    "reportingCodesWithheld",
    "exceptionExclusion",
    "addedByOrganization",
    "practiceMeasure",
)


def build_findings(report: ReviewReport, billed: tuple[Code, ...], icd: IcdRelease) -> list[Finding]:
    verdicts = {item.code.upper(): item for item in (report.code_review.items if report.code_review else [])}
    findings: list[Finding] = []
    timing: VisitTime | None = None
    if report.em is not None:
        findings += visit_findings(report.em, billed, report.code_review)
        timing = additions.visit_time(report.em, findings[0])
    findings += cpt_findings(billed, verdicts, timing, tuple(report.em.evidence) if report.em else ())
    findings += additions.opportunity_findings(report.code_review, {item.code_after for item in findings})
    if report.diagnoses is not None:
        findings += diagnosis_findings(report.diagnoses, billed, icd)
    hcc_model = hcc_model_for(report.hcc.paymentYear) if report.hcc is not None else None
    findings += risk_adjustment_findings(report, billed, icd, hcc_model)
    findings += cdi_findings(_section(report.cdi), billed)
    findings += audit_findings(_section(report.audit))
    findings += mips_findings(_section(report.mips))
    return findings


def suggested_claim(report: ReviewReport, billed: tuple[Code, ...], icd: IcdRelease) -> tuple[Code, ...]:
    findings = build_findings(report, billed, icd)
    return claim(billed, findings, choices_for(findings, {}))


def visit_findings(em: EmReview, billed: tuple[Code, ...], review: CodeReview | None = None) -> list[Finding]:
    visit = em_finding(em, billed, review)
    add_ons = additions.add_on_findings(em, billed, visit)
    return [visit, *additions.modifier_findings(em, billed, visit, add_ons), *add_ons]


def em_finding(em: EmReview, billed: tuple[Code, ...], review: CodeReview | None = None) -> Finding:
    billed_em = next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)
    verdict = _billed_verdict(review, billed_em)
    visit = supported_visit(em, billed_em, verdict)
    comparison = compare_em(billed_em, visit.code)
    em_reason = review.em_reason if review else ""
    stated = (em.justification or em_reason) if comparison.direction in LEAD_DIRECTIONS else ""
    because = visit.explanation or stated or " ".join(part for part in (em_reason, em.justification) if part)
    detail = {
        "family": comparison.family,
        "level_difference": comparison.level_difference,
        "basis": em.basis,
        "mdm_level": visit.mdm,
        "mdm_elements": visit.elements.model_dump() if visit.elements else None,
        "time_minutes": em.time_minutes,
        "next_level_needs": em.next_level_needs,
        "alternative_code": _alternative(em.alternative_code, visit.code),
        "alternative_reason": em.alternative_reason if _alternative(em.alternative_code, visit.code) else None,
        "model_code": em.code,
        "rail": visit.rail,
        "drugs_managed": [drug.model_dump() for drug in em.drugs_managed],
    }
    title = describe_em(visit.code) if visit.code else "Visit level could not be confirmed"
    action = comparison.direction if visit.code else "review"
    default = "keep" if action in ("keep", "not_applicable") else "accept"
    reasoning = visit_reasoning(billed_em, visit.code, action, because)
    return Finding(
        "em", "em", action, title or "", reasoning, billed_em, visit.code, tuple(em.evidence), None, detail, default
    )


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


def cpt_findings(
    billed: tuple[Code, ...], verdicts: dict[str, Any], timing: VisitTime | None = None, evidence: tuple[str, ...] = ()
) -> list[Finding]:
    procedures = [code for code in billed if code.type == "CPT" and not is_em_code(code.code)]
    found = [_cpt_finding(code, verdicts.get(code.code), timing, evidence) for code in procedures]
    return [finding for finding in found if finding is not None]


def _cpt_finding(
    code: Code, verdict: CodeVerdict | None, timing: VisitTime | None, evidence: tuple[str, ...]
) -> Finding | None:
    prolonged = additions.prolonged_finding(code, timing, evidence) if timing is not None else None
    if prolonged is not None:
        return prolonged
    if not is_known_cpt(code.code):
        return Finding(
            "code_review",
            f"cpt:{code.code}",
            "review",
            "Not in the CMS fee schedule",
            f"{code.code} is not a 2026 physician fee schedule code.",
            code.code,
        )
    if verdict is None or verdict.verdict == "keep":
        return None
    after = verdict.suggested_code if verdict.suggested_code and is_known_cpt(verdict.suggested_code) else None
    action = "remove" if verdict.verdict == "remove" else ("replace" if after else "review")
    return Finding(
        "code_review",
        f"cpt:{code.code}",
        action,
        "Procedure code",
        verdict.reason,
        code.code,
        after,
        tuple(verdict.evidence),
    )


def diagnosis_findings(diagnoses: list[DiagnosisFinding], billed: tuple[Code, ...], icd: IcdRelease) -> list[Finding]:
    documented = {format_icd(dx.icd10): dx for dx in diagnoses if dx.icd10}
    matched: set[str] = set()
    findings = [
        _billed_diagnosis(format_icd(code.code), documented, matched, icd) for code in billed if code.type == "ICD-10"
    ]
    for key, dx in documented.items():
        if key not in matched:
            findings += _unbilled_diagnosis(key, dx, icd)
    return findings


def _billed_diagnosis(
    code: str, documented: dict[str, DiagnosisFinding], matched: set[str], icd: IcdRelease
) -> Finding:
    entry = icd.get(code)
    exact = documented.get(code)
    sibling = None if exact else _same_category_documented(code, documented, icd)
    if exact is not None:
        matched.add(code)
        return _status_finding(code, exact, entry is not None and entry.billable)
    if sibling is not None:
        matched.add(format_icd(sibling.icd10))
        return Finding(
            "diagnosis",
            f"dx:{code}",
            "replace",
            sibling.name,
            _replacement_reason(code, format_icd(sibling.icd10), icd),
            code,
            format_icd(sibling.icd10),
            tuple(sibling.evidence),
            detail={"meat": sibling.meat},
        )
    if entry is None or not entry.billable:
        return Finding(
            "diagnosis",
            f"dx:{code}",
            "review",
            "Not a billable ICD-10-CM code",
            f"{code} is not billable in ICD-10-CM {icd.release}.",
            code,
            detail={"options": [item.code for item in icd.more_specific(code)[:8]]},
        )
    return Finding(
        "diagnosis",
        f"dx:{code}",
        "remove",
        entry.description,
        "Not found in the documentation. Remove it, or ask the provider to document it.",
        code,
    )


def _status_finding(code: str, dx: DiagnosisFinding, billable: bool) -> Finding:
    detail = {"meat": dx.meat, "suggestion": dx.suggestion, "status": dx.status}
    if not billable:
        return Finding(
            "diagnosis",
            f"dx:{code}",
            "review",
            dx.name,
            "Not a billable code for this date.",
            code,
            evidence=tuple(dx.evidence),
            detail=detail,
        )
    action, choice = {
        "supported": ("keep", "keep"),
        "needs_specificity": ("ask", "ask"),
        "suspected": ("ask", "ask"),
        "unsupported": ("remove", "accept"),
    }[dx.status]
    reasoning = dx.suggestion if action == "ask" and dx.suggestion else dx.meat
    return Finding(
        "diagnosis",
        f"dx:{code}",
        action,
        dx.name,
        reasoning,
        code,
        None,
        tuple(dx.evidence),
        detail=detail,
        default_choice=choice,
    )


def _unbilled_diagnosis(code: str, dx: DiagnosisFinding, icd: IcdRelease) -> list[Finding]:
    entry = icd.get(code)
    if dx.status == "unsupported" or entry is None or not entry.billable:
        return []
    action, choice = ("add", "add") if dx.status == "supported" else ("ask", "ask")
    return [
        Finding(
            "diagnosis",
            f"dx:{code}",
            action,
            dx.name,
            dx.meat or dx.suggestion,
            None,
            code,
            tuple(dx.evidence),
            detail={"meat": dx.meat, "suggestion": dx.suggestion, "status": dx.status},
            default_choice=choice,
        )
    ]


def _replacement_reason(code: str, documented_code: str, icd: IcdRelease) -> str:
    entry = icd.get(code)
    if entry is None or not entry.billable or icd.is_unspecified(code):
        return f"{code} is less specific than what the note documents."
    return f"The note documents {documented_code}, not {code}."


def _same_category_documented(
    code: str, documented: dict[str, DiagnosisFinding], icd: IcdRelease
) -> DiagnosisFinding | None:
    category = code[:3]
    candidates = [
        dx
        for key, dx in documented.items()
        if key[:3] == category
        and key != code
        and dx.status in ("supported", "needs_specificity")
        and (found := icd.get(key)) is not None
        and found.billable
    ]
    return candidates[0] if len(candidates) == 1 else None


def cdi_findings(cdi: dict[str, Any] | None, billed: tuple[Code, ...] = ()) -> list[Finding]:
    if not cdi:
        return []
    billed_codes = {code.code.upper(): code.code for code in billed}
    gaps = [_gap_finding(gap, billed_codes) for gap in cdi.get("specificityGaps", [])]
    queries = [_query_finding(query, billed_codes) for query in cdi.get("queryRecommendations", [])]
    return gaps + queries


def _gap_finding(gap: dict[str, Any], billed_codes: dict[str, str]) -> Finding:
    detail = {
        "recommendation": gap.get("recommendation"),
        "suggested_text": gap.get("suggestedText"),
        "billed_code": _billed_code(gap, billed_codes),
    }
    return Finding(
        "cdi_gap",
        gap["id"],
        "info",
        gap["finding"],
        gap.get("rationale") or gap.get("recommendation", ""),
        gap.get("replacesIcdCode") or None,
        gap.get("suggestedIcdCode") or None,
        tuple(filter(None, [gap.get("currentDocumentation")])),
        gap.get("priority"),
        detail,
        "keep",
    )


def _query_finding(query: dict[str, Any], billed_codes: dict[str, str]) -> Finding:
    detail = {
        "options": query.get("options") or [],
        "section": query.get("targetSection") or None,
        "suggested_text": query.get("suggestedText"),
        "billed_code": _billed_code(query, billed_codes),
    }
    evidence = tuple(query.get("evidence") or [])
    return Finding(
        "cdi_query",
        query["id"],
        "ask",
        query["query"],
        query.get("reason", ""),
        None,
        None,
        evidence,
        None,
        detail,
        "ask",
    )


def _billed_code(item: dict[str, Any], billed_codes: dict[str, str]) -> str | None:
    named = str(item.get("billedCode") or "").strip().upper()
    return billed_codes.get(named)


def audit_findings(audit: dict[str, Any] | None) -> list[Finding]:
    if not audit:
        return []
    risks = [
        Finding(
            "audit_risk",
            risk["id"],
            "info",
            risk["risk"],
            risk.get("recommendation", ""),
            severity=risk.get("severity"),
            default_choice="keep",
        )
        for risk in audit.get("riskAreas", [])
    ]
    notes = [
        Finding(
            "audit_finding",
            finding.get("id") or f"finding:{index}",
            "info",
            finding.get("title", ""),
            finding.get("detail", ""),
            severity=finding.get("severity"),
            default_choice="keep",
        )
        for index, finding in enumerate(audit.get("findings", []))
    ]
    return risks + notes


def mips_findings(mips: dict[str, Any] | None) -> list[Finding]:
    if not mips:
        return []
    return [
        Finding(
            "mips",
            f"mips:{measure.get('mipsId')}",
            "info",
            measure.get("measureName", ""),
            measure.get("eligibilityRationale", ""),
            default_choice="keep",
            detail={key: measure.get(key) for key in MIPS_DETAIL_KEYS},
        )
        for measure in mips.get("eligibleMeasures", [])
    ]


def _section(section: BaseModel | dict[str, Any] | None) -> dict[str, Any] | None:
    if isinstance(section, BaseModel):
        return section.model_dump()
    return section
