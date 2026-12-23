from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date
from typing import Any

from app.ai.audit import AuditChecklistOutput
from app.ai.contracts import CodeReview, CodeVerdict, DiagnosisFinding, EmReview, ReviewReport
from app.ai.evidence import meat_states
from app.codes.billing_codes import Code
from app.codes.cms_codes import is_priced
from app.codes.em import is_em_code
from app.codes.fees import pays_more
from app.codes.hcc import hcc_model_for
from app.codes.icd import IcdRelease, format_icd
from app.codes.icd_conventions import conventions_for
from app.codes.payer_rules import SEPARATE_VISIT_MODIFIER
from app.codes.prolonged import COGNITIVE_ASSESSMENT, PROLONGED_CODES, VisitTime
from app.services import code_additions as additions
from app.services.audit_wording import ALIGNED, aligned_audit
from app.services.billed_code_checks import (
    is_cms_code,
    unconfirmed_code_finding,
    unpriced_code_finding,
    with_keep_reason,
)
from app.services.chosen_visit_types import visit_type_visit, with_visit_type_reason
from app.services.critical_care import with_critical_care
from app.services.diagnosis_conflicts import ask_about_conflicts
from app.services.finding import VISIT_KIND, WITH_RAISE, Encounter, Finding, has_verified_meat, is_procedure
from app.services.finding_why import with_why
from app.services.level_questions import level_questions
from app.services.prolonged_families import one_prolonged_family
from app.services.risk_adjustment import risk_adjustment_findings
from app.services.routing import choices_for, claim
from app.services.section_findings import audit_findings, cdi_findings, mips_findings, section_data
from app.services.telehealth_visits import telehealth_visit, with_setting_reason
from app.services.visit_level import em_finding, unread_visit
from app.services.visit_lines import judged_first, visit_line_findings, with_separate_time

__all__ = [
    "Finding",
    "build_findings",
    "cpt_findings",
    "diagnosis_findings",
    "em_finding",
    "suggested_claim",
    "visit_findings",
]

SUPPORTED = "supported"
BESIDE_PROCEDURE_KEY = "beside_procedure"
BESIDE_PROCEDURE = "A procedure is billed without a visit code, so the coder decides; accepting adds {added}."
UNVERIFIED_MEAT = (
    "Bodha could not find this condition assessed, with its monitoring, evaluation or treatment, in the note's own "
    "words, so it asks before adding it."
)


def build_findings(
    report: ReviewReport,
    billed: tuple[Code, ...],
    icd: IcdRelease,
    *,
    encounter: Encounter | None = None,
    templated_time: bool = False,
    failed_sections: Collection[str] = (),
) -> list[Finding]:
    verdicts = {item.code.upper(): item for item in (report.code_review.items if report.code_review else [])}
    place_code = encounter.place_code if encounter else None
    judged = judged_first(billed, verdicts)
    findings, timing = _visit_part(report, judged, encounter, templated_time=templated_time, unread=failed_sections)
    visit = findings[0] if report.em is not None else None
    plan, service_date = (encounter.payer_plan, encounter.service_date) if encounter else (None, None)
    evidence = tuple(report.em.evidence) if report.em else ()
    findings += visit_line_findings(judged, verdicts, visit, service_date)
    findings += cpt_findings(billed, verdicts, timing, evidence, service_date=service_date)
    taken = {item.code_after for item in findings}
    findings += additions.opportunity_findings(report.code_review, taken, timing)
    findings = one_prolonged_family(findings, billed, plan)
    findings = with_critical_care(findings, billed, timing, plan)
    if report.diagnoses is not None:
        diagnoses = diagnosis_findings(report.diagnoses, billed, icd)
        findings += ask_about_conflicts(diagnoses, conventions_for(icd.release))
    hcc_model = hcc_model_for(report.hcc.paymentYear) if report.hcc is not None else None
    findings += risk_adjustment_findings(report, billed, icd, hcc_model, place_code=place_code)
    findings += cdi_findings(section_data(report.cdi), billed)
    audits = audit_findings(aligned_audit(section_data(report.audit), visit))
    findings += [replace(item, detail={**item.detail, ALIGNED: True}) for item in audits]
    findings += mips_findings(section_data(report.mips))
    return with_why(findings)


def _visit_part(
    report: ReviewReport,
    billed: tuple[Code, ...],
    encounter: Encounter | None,
    *,
    templated_time: bool,
    unread: Collection[str],
) -> tuple[list[Finding], VisitTime | None]:
    if report.em is None:
        return ([unread_visit(billed)] if VISIT_KIND in unread else []), None
    service_date = _service_date(encounter)
    place_code = encounter.place_code if encounter else None
    setting = telehealth_visit(report.em, billed, place_code, service_date=service_date)
    em = visit_type_visit(setting, billed, encounter)
    found = visit_findings(
        em,
        billed,
        report.code_review,
        audit=report.audit,
        templated_time=templated_time,
        service_date=service_date,
        diagnoses=report.diagnoses or (),
        encounter=encounter,
    )
    found[0] = with_visit_type_reason(with_setting_reason(found[0], report.em, setting), setting, em)
    return found, additions.visit_time(em, found[0], service_date=service_date)


def suggested_claim(
    report: ReviewReport,
    billed: tuple[Code, ...],
    icd: IcdRelease,
    *,
    encounter: Encounter | None = None,
    templated_time: bool = False,
) -> tuple[Code, ...]:
    findings = build_findings(report, billed, icd, encounter=encounter, templated_time=templated_time)
    raised = {item.key: "accept" for item in findings if _raised(item)}
    return claim(billed, findings, choices_for(findings, {}) | raised)


def _raised(item: Finding) -> bool:
    return (item.kind == VISIT_KIND and item.action == "raise") or WITH_RAISE in item.detail


def visit_findings(
    em: EmReview,
    billed: tuple[Code, ...],
    review: CodeReview | None = None,
    *,
    audit: AuditChecklistOutput | None = None,
    templated_time: bool = False,
    service_date: date | None = None,
    diagnoses: Sequence[DiagnosisFinding] = (),
    encounter: Encounter | None = None,
) -> list[Finding]:
    conventions = encounter.practice_coders if encounter else True
    counting = {"templated_time": templated_time, "diagnoses": diagnoses, "conventions": conventions}
    visit = em_finding(em, billed, review, audit=audit, service_date=service_date, **counting)
    held = held_if_paid_more(visit, service_date, encounter.place_code if encounter else None)
    visit = with_separate_time(held_beside_procedure(held, billed), billed)
    add_ons = additions.add_on_findings(em, billed, visit, service_date=service_date)
    modifiers = additions.modifier_findings(em, billed, visit, add_ons, encounter=encounter)
    planning = additions.care_planning_time_finding(em, billed, review)
    return [visit, *modifiers, *add_ons, *([planning] if planning else []), *level_questions(visit)]


def held_if_paid_more(visit: Finding, service_date: date | None, place_code: str | None = None) -> Finding:
    if visit.action != "replace" or not visit.code_before or not visit.code_after:
        return visit
    if not pays_more(visit.code_after, visit.code_before, service_date=service_date, place_code=place_code):
        return visit if is_priced(visit.code_after, service_date) else replace(visit, default_choice="keep")
    return replace(visit, default_choice="keep", detail={**visit.detail, "pays_more": True})


def held_beside_procedure(visit: Finding, billed: tuple[Code, ...]) -> Finding:
    if visit.action != "add" or not any(is_procedure(code) for code in billed) or not visit.code_after:
        return visit
    added = f"{visit.code_after}-{SEPARATE_VISIT_MODIFIER}"
    reasoning = " ".join(part for part in (visit.reasoning, BESIDE_PROCEDURE.format(added=added)) if part)
    detail = {**visit.detail, BESIDE_PROCEDURE_KEY: True}
    return replace(visit, reasoning=reasoning, default_choice="keep", detail=detail)


def _service_date(encounter: Encounter | None) -> date | None:
    return encounter.service_date if encounter else None


def cpt_findings(
    billed: tuple[Code, ...],
    verdicts: dict[str, Any],
    timing: VisitTime | None = None,
    evidence: tuple[str, ...] = (),
    *,
    service_date: date | None = None,
) -> list[Finding]:
    lines = _procedure_lines(billed)
    beside = _beside_assessment(timing, billed)
    found = [_cpt_finding(code, verdicts.get(code.code), beside, evidence, service_date) for code in lines]
    return [finding for finding in found if finding is not None]


def _procedure_lines(billed: tuple[Code, ...]) -> list[Code]:
    lines: dict[str, Code] = {}
    for code in billed:
        if code.type != "CPT" or is_em_code(code.code):
            continue
        first = lines.setdefault(code.code, code)
        if first is not code and code.code in PROLONGED_CODES:
            lines[code.code] = replace(first, units=first.units + code.units)
    return list(lines.values())


def _beside_assessment(timing: VisitTime | None, billed: tuple[Code, ...]) -> VisitTime | None:
    if timing is None or timing.code is not None or all(code.code != COGNITIVE_ASSESSMENT for code in billed):
        return timing
    return VisitTime(COGNITIVE_ASSESSMENT, timing.minutes is not None, timing.minutes, timing.service_date)


def _cpt_finding(
    code: Code,
    verdict: CodeVerdict | None,
    timing: VisitTime | None,
    evidence: tuple[str, ...],
    service_date: date | None,
) -> Finding | None:
    prolonged = additions.prolonged_finding(code, timing, evidence) if timing is not None else None
    if prolonged is not None:
        return _with_verdict(prolonged, verdict)
    unconfirmed = unconfirmed_code_finding(code.code, service_date)
    if unconfirmed is not None:
        return unconfirmed
    if verdict is None or verdict.verdict == "keep":
        return unpriced_code_finding(code.code, service_date)
    suggested = (verdict.suggested_code or "").strip().upper()
    after = suggested if suggested and is_cms_code(suggested, service_date) else None
    action = "remove" if verdict.verdict == "remove" else ("replace" if after else "review")
    found = Finding(
        "code_review",
        f"cpt:{code.code}",
        action,
        "Procedure code",
        verdict.reason,
        code.code,
        after,
        tuple(verdict.evidence),
    )
    return with_keep_reason(found) if action == "review" else found


def _with_verdict(prolonged: Finding, verdict: CodeVerdict | None) -> Finding:
    if WITH_RAISE not in prolonged.detail or verdict is None or verdict.verdict == "keep" or not verdict.reason:
        return prolonged
    return replace(prolonged, reasoning=f"{prolonged.reasoning} {verdict.reason}")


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
            detail=_meat_detail(sibling),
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
    detail = _diagnosis_detail(dx)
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
    detail = _diagnosis_detail(dx)
    unverified = dx.status == SUPPORTED and not has_verified_meat(detail)
    action = "add" if dx.status == SUPPORTED and not unverified else "ask"
    reasoning = " ".join(part for part in (UNVERIFIED_MEAT if unverified else "", dx.meat or dx.suggestion) if part)
    return [
        Finding(
            "diagnosis",
            f"dx:{code}",
            action,
            dx.name,
            reasoning,
            None,
            code,
            tuple(dx.evidence),
            detail=detail,
            default_choice=action,
        )
    ]


def _diagnosis_detail(dx: DiagnosisFinding) -> dict[str, Any]:
    return {**_meat_detail(dx), "suggestion": dx.suggestion, "status": dx.status}


def _meat_detail(dx: DiagnosisFinding) -> dict[str, Any]:
    if dx.meat_elements is None:
        return {"meat": dx.meat}
    return {"meat": dx.meat, "meat_elements": meat_states(dx.meat_elements)}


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
