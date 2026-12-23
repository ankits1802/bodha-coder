from datetime import date

import pytest

from app.ai.contracts import DiagnosisFinding, ReviewReport
from app.codes.billing_codes import Code
from app.codes.icd import load_catalog
from app.services.findings import Finding, build_findings
from app.services.routing import choices_for, claim, levels_above, open_questions, place
from tests.em_reports import em_at
from tests.verified_meat import verified_meat

BILLED = (Code("99215", "CPT"), Code("I10", "ICD-10"), Code("E11.9", "ICD-10"), Code("N18.30", "ICD-10"))


def _diagnosis(code: str, status: str, name: str) -> DiagnosisFinding:
    elements = verified_meat(name, treat="documented")
    return DiagnosisFinding(
        name=name, icd10=code, status=status, meat="documented", evidence=[name], meat_elements=elements
    )


@pytest.fixture(scope="module")
def findings() -> list[Finding]:
    report = ReviewReport(
        em=em_at("99214", "Moderate", justification="Moderate decision-making."),
        diagnoses=[
            _diagnosis("E11.65", "supported", "Type 2 diabetes with hyperglycemia"),
            _diagnosis("I12.9", "supported", "Hypertensive chronic kidney disease"),
            _diagnosis("N18.30", "needs_specificity", "CKD, stable"),
            _diagnosis("R20.2", "supported", "Tingling in both feet"),
        ],
    )
    return build_findings(report, BILLED, load_catalog().for_service_date(date(2026, 11, 25)))


def _by_key(findings: list[Finding]) -> dict[str, Finding]:
    return {finding.key: finding for finding in findings}


def test_each_billed_and_documented_code_gets_one_suggestion(findings):
    items = _by_key(findings)
    assert (items["em"].action, items["em"].code_before, items["em"].code_after) == ("lower", "99215", "99214")
    assert (items["dx:E11.9"].action, items["dx:E11.9"].code_after) == ("replace", "E11.65")
    assert items["dx:E11.9"].reasoning == "The note documents E11.65, not E11.9."
    assert items["dx:I10"].action == "remove"
    assert (items["dx:I12.9"].action, items["dx:I12.9"].code_after) == ("add", "I12.9")
    assert items["dx:N18.30"].action == "ask"
    assert items["dx:R20.2"].action == "add"
    assert "dx:E11.65" not in items


def test_default_choices_build_the_suggested_claim(findings):
    choices = choices_for(findings, {})
    labels = [code.label() for code in claim(BILLED, findings, choices)]
    assert labels == ["99214", "E11.65", "N18.30", "I12.9", "R20.2"]


def test_keeping_the_billed_level_keeps_it_on_the_claim(findings):
    choices = choices_for(findings, {"em": "keep", "dx:I10": "keep"})
    labels = [code.label() for code in claim(BILLED, findings, choices)]
    assert labels[:2] == ["99215", "I10"]


def test_an_upcoded_visit_asks_about_each_short_element_beside_the_needs_detail_diagnosis(findings):
    questions = open_questions(findings, choices_for(findings, {}))
    assert [item.key for item in questions] == ["level:problems", "level:data", "level:risk", "dx:N18.30"]
    assert {item.kind for item in questions[:3]} == {"cdi_query"}


def test_one_level_too_high_goes_to_a_coder(findings):
    placement = place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placement.lane, placement.reason, placement.headline) == ("coder", "code_changes", "Billed too high")


def test_two_levels_too_high_goes_to_compliance_unless_cleared():
    em = Finding("em", "em", "lower", "Nursing facility", "", "99310", "99308", detail={"level_difference": 2})
    placed = place([em], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.reason, placed.headline) == ("compliance", "levels_too_high", "2 levels too high")
    assert place([em], flagged=False, cleared=True, awaiting_provider=False, billed_diagnoses=True).lane == "coder"


def test_the_gap_from_the_uploaded_code_sends_an_edited_note_to_compliance_unless_cleared():
    em = Finding("em", "em", "keep", "Office visit", "", "99213", "99213", default_choice="keep")
    gap = levels_above("99215", em)
    asked = {"flagged": False, "awaiting_provider": False, "billed_diagnoses": True, "uploaded_gap": gap}
    placed = place([em], cleared=False, **asked)
    assert (gap, placed.reason, placed.headline) == (2, "levels_too_high", "2 levels too high")
    assert place([em], cleared=True, **asked).lane == "approve"


def test_the_uploaded_code_is_measured_against_the_level_the_note_reaches():
    capped = Finding("em", "em", "raise", "", "", "99211", "99212", detail={"raise_target": "99214"})
    family = Finding("em", "em", "replace", "", "", "99203", "99213")
    assert (levels_above("99215", capped), levels_above("99215", family), levels_above("99212", family)) == (1, 2, 0)


@pytest.mark.parametrize(
    ("billed", "supported", "lane"),
    [
        ("99205", "99212", "compliance"),
        ("99205", "99213", "compliance"),
        ("99205", "99214", "coder"),
        ("99204", "99211", "compliance"),
        ("99203", "99213", "coder"),
        ("99202", "99215", "coder"),
        ("99306", "99308", "compliance"),
        ("99291", "99213", "coder"),
    ],
)
def test_a_visit_of_the_wrong_family_goes_to_compliance_when_its_level_is_two_or_more_too_high(billed, supported, lane):
    em = Finding("em", "em", "replace", "Office visit", "", billed, supported)
    placed = place([em], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert placed.lane == lane
    cleared = place([em], flagged=False, cleared=True, awaiting_provider=False, billed_diagnoses=True)
    assert cleared.lane == "coder"


def test_a_better_paid_family_stays_with_the_coder():
    em = Finding("em", "em", "replace", "", "", "99205", "99212", detail={"pays_more": True}, default_choice="keep")
    placed = place([em], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert placed.lane == "coder"


def test_a_critical_audit_risk_goes_to_compliance():
    risk = Finding("audit_risk", "risk-1", "info", "Cloned note", "", severity="Critical", default_choice="keep")
    placed = place([risk], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.reason, placed.headline) == ("compliance", "audit_risk", "Critical audit risk")


def test_matching_codes_are_ready_to_approve():
    em = Finding("em", "em", "keep", "Office visit", "", "99214", "99214", default_choice="keep")
    placement = place([em], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placement.lane, placement.reason, placement.headline) == ("approve", "matches", "Matches the note")


def test_a_pending_provider_request_waits_on_the_provider(findings):
    placed = place(findings, flagged=False, cleared=False, awaiting_provider=True, billed_diagnoses=True)
    assert (placed.lane, placed.reason) == ("provider", "waiting_on_provider")
