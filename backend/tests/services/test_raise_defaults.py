from datetime import date

from app.ai.contracts import EmReview, ProblemEvidence, ReviewReport, RiskEvidence
from app.codes.billing_codes import Code
from app.services.findings import build_findings, suggested_claim
from app.services.override_reasons import departs_from_bodha
from app.services.routing import choices_for, claim, place

SERVICE_DATE = date(2026, 10, 20)
PROGRESSING = ProblemEvidence(
    name="Hypertension",
    category="chronic_progressing",
    assessment_quote="Hypertension, above goal",
    plan_quote="increase lisinopril to 20 mg daily",
)
CHANGED = RiskEvidence(
    kind="prescription_drug",
    drug="lisinopril",
    decision="change",
    effect_quote="BP 156/88",
    quote="increase lisinopril to 20 mg daily",
)
REPORT = ReviewReport(em=EmReview(code="99309", problems=[PROGRESSING], risk=[CHANGED]))
BILLED = (Code("99308", "CPT"), Code("I10", "ICD-10"))


def test_a_raise_is_kept_at_the_billed_level_until_the_coder_accepts_it(icd_catalog):
    findings = build_findings(REPORT, BILLED, icd_catalog.for_service_date(SERVICE_DATE))
    visit = next(item for item in findings if item.kind == "em")
    assert (visit.action, visit.code_after, visit.default_choice) == ("raise", "99309", "keep")
    assert [code.code for code in claim(BILLED, findings, choices_for(findings, {}))] == ["99308", "I10"]
    accepted = choices_for(findings, {"em": "accept"})
    assert [code.code for code in claim(BILLED, findings, accepted)] == ["99309", "I10"]


def test_keeping_a_raise_needs_no_reason_but_keeping_a_lowered_level_does(icd_catalog):
    release = icd_catalog.for_service_date(SERVICE_DATE)
    visit = next(item for item in build_findings(REPORT, BILLED, release) if item.kind == "em")
    assert departs_from_bodha(visit, "keep") is False
    assert departs_from_bodha(visit, "accept") is False
    lowered = build_findings(REPORT, (Code("99310", "CPT"),), release)[0]
    assert (lowered.action, lowered.code_after) == ("lower", "99309")
    assert departs_from_bodha(lowered, "keep") is True


def test_a_raise_goes_to_the_coder_and_bodhas_suggested_claim_carries_it(icd_catalog):
    release = icd_catalog.for_service_date(SERVICE_DATE)
    findings = build_findings(REPORT, BILLED, release)
    placed = place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.headline) == ("coder", "Billed too low")
    assert [code.code for code in suggested_claim(REPORT, BILLED, release)] == ["99309", "I10"]


def test_bodhas_suggested_claim_leaves_out_a_time_statement_copied_across_patients(icd_catalog):
    release = icd_catalog.for_service_date(SERVICE_DATE)
    timed = EmReview(
        code="99310",
        basis="Time",
        problems=[PROGRESSING],
        time_minutes=45,
        time_quote="Total time on the date of service: 45 minutes.",
    )
    report, billed = ReviewReport(em=timed), (Code("99310", "CPT"), Code("I10", "ICD-10"))
    assert [code.code for code in suggested_claim(report, billed, release)] == ["99310", "I10"]
    templated = suggested_claim(report, billed, release, templated_time=True)
    assert [code.code for code in templated] == ["99307", "I10"]
