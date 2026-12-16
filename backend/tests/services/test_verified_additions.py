from datetime import date

import pytest

from app.ai.contracts import DiagnosisFinding, MeatElement, MeatElements, ReviewReport
from app.codes.billing_codes import Code
from app.services.finding import has_verified_meat
from app.services.findings import build_findings
from app.services.routing import choices_for, claim, place
from tests.em_reports import em_at
from tests.verified_meat import met, verified_meat

CPT_ONLY = (Code("99214", "CPT"),)
ASSESSED = "Hypertension above goal"
NOT_FOUND = MeatElement(present=True, quote="started lisinopril", state="not_found")
FOUND = {"state": "met", "quote": "Hypertension above goal"}
MISSING = {"state": "not_found", "quote": "started lisinopril"}


@pytest.fixture(scope="module")
def icd(icd_catalog):
    return icd_catalog.for_service_date(date(2026, 11, 25))


def _findings(icd, elements: MeatElements | None):
    hypertension = DiagnosisFinding(
        name="Hypertension",
        icd10="I10",
        status="supported",
        meat="Treated today.",
        evidence=[ASSESSED],
        meat_elements=elements,
    )
    return build_findings(ReviewReport(em=em_at("99214", "Moderate"), diagnoses=[hypertension]), CPT_ONLY, icd)


@pytest.mark.parametrize(
    ("elements", "action"),
    [
        (None, "ask"),
        (MeatElements(assess=met(ASSESSED)), "ask"),
        (MeatElements(assess=met(ASSESSED), treat=NOT_FOUND), "ask"),
        (MeatElements(evaluate=met("BP 150/92"), treat=met("add amlodipine")), "ask"),
        (verified_meat(ASSESSED, treat="add amlodipine"), "add"),
        (verified_meat(ASSESSED, evaluate="BP 150/92"), "add"),
        (verified_meat(ASSESSED, monitor="BP 150/92"), "add"),
    ],
)
def test_a_supported_diagnosis_is_added_only_when_its_assessment_and_one_more_element_are_in_the_note(
    icd, elements, action
):
    item = next(item for item in _findings(icd, elements) if item.key == "dx:I10")
    assert (item.action, item.default_choice, item.code_before, item.code_after) == (action, action, None, "I10")


def test_an_unverified_diagnosis_is_asked_about_and_stays_off_a_cpt_only_claim(icd):
    findings = _findings(icd, None)
    item = next(item for item in findings if item.key == "dx:I10")

    placed = place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=False)

    assert (placed.lane, placed.reason) == ("provider", "questions")
    assert [code.label() for code in claim(CPT_ONLY, findings, choices_for(findings, {}))] == ["99214"]
    assert item.reasoning.startswith("Bodha could not find this condition assessed")
    assert [rule["id"] for rule in item.detail["why"]["rules"]] == ["icd.coexisting"]


@pytest.mark.parametrize(
    ("elements", "verified"),
    [
        ({"assess": FOUND, "treat": FOUND}, True),
        ({"assess": FOUND, "monitor": FOUND, "treat": MISSING}, True),
        ({"assess": FOUND, "treat": MISSING}, False),
        ({"monitor": FOUND, "evaluate": FOUND, "treat": FOUND}, False),
        ({"assess": MISSING, "treat": FOUND}, False),
    ],
)
def test_stored_elements_verify_an_addition_only_with_assess_and_another_element_met(elements, verified):
    assert has_verified_meat({"meat": "Assessed.", "meat_elements": elements}) is verified


def test_a_reading_without_elements_verifies_nothing():
    assert has_verified_meat({"meat": "Assessed.", "status": "supported"}) is False
