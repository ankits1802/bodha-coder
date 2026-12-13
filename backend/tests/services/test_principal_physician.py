from datetime import date

import pytest

from app.ai.contracts import ModifierSuggestion, ReviewReport
from app.codes.billing_codes import Code
from app.codes.icd import load_catalog
from app.services.finding import Encounter
from app.services.findings import build_findings
from app.services.routing import choices_for, claim
from tests.em_reports import em_at

SERVICE_DATE = date(2026, 11, 17)
BILLED = (Code("99305", "CPT"), Code("S72.001D", "ICD-10"))
ATTENDING = "I am his attending physician for this stay and oversee his care here."
NAMED = "Attending physician: Dorian Quellmont, MD."
MEDICARE = Encounter("31", SERVICE_DATE, True, "medicare", True, "Dorian Quellmont")


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _modifier(icd, encounter: Encounter | None, *found: str):
    suggestion = ModifierSuggestion(modifier="AI", reason="Principal physician of record.", evidence=list(found))
    em = em_at("99305", "Moderate", modifiers=[suggestion.model_copy(update={"found": list(found)})])
    findings = build_findings(ReviewReport(em=em), BILLED, icd, encounter=encounter)
    return next(item for item in findings if item.kind == "modifier"), findings


@pytest.mark.parametrize("quote", [ATTENDING, NAMED])
def test_ai_is_added_for_a_medicare_physician_the_note_names_attending(icd, quote):
    item, findings = _modifier(icd, MEDICARE, quote)
    assert (item.action, item.code_before, item.code_after, item.default_choice) == (
        "add",
        "99305",
        "99305-AI",
        "accept",
    )
    assert "99305-AI" in [code.label() for code in claim(BILLED, findings, choices_for(findings, {}))]


@pytest.mark.parametrize(
    ("encounter", "quotes"),
    [
        (Encounter("31", SERVICE_DATE, True, "commercial", True, "Dorian Quellmont"), (ATTENDING,)),
        (Encounter("31", SERVICE_DATE, True, None, True, "Dorian Quellmont"), (ATTENDING,)),
        (Encounter("31", SERVICE_DATE, True, "medicare", False, "Imara Coldbrook"), (ATTENDING,)),
        (MEDICARE, ()),
        (MEDICARE, ("Hip fracture after hemiarthroplasty, healing as expected.",)),
        (MEDICARE, ("Attending physician: Avery Quillfeather, MD.",)),
        (None, (ATTENDING,)),
    ],
)
def test_ai_without_its_payer_physician_or_found_quote_is_a_review_item_that_keeps_the_claim(icd, encounter, quotes):
    item, findings = _modifier(icd, encounter, *quotes)
    assert (item.action, item.code_after, item.default_choice) == ("review", None, "keep")
    assert item.reasoning.startswith("Bodha does not add modifier AI to 99305. Modifier AI needs a Medicare")
    assert "99305-AI" not in [code.label() for code in claim(BILLED, findings, choices_for(findings, {}))]


def test_an_ai_quote_the_model_gave_but_the_note_does_not_hold_is_not_found(icd):
    suggestion = ModifierSuggestion(modifier="AI", evidence=[ATTENDING])
    em = em_at("99305", "Moderate", modifiers=[suggestion])
    findings = build_findings(ReviewReport(em=em), BILLED, icd, encounter=MEDICARE)
    item = next(found for found in findings if found.kind == "modifier")
    assert (item.action, item.default_choice) == ("review", "keep")
