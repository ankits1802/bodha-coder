from datetime import date

import pytest

from app.ai.contracts import ModifierSuggestion, ReviewReport
from app.ai.evidence import verified_em
from app.codes.billing_codes import Code
from app.codes.icd import load_catalog
from app.services.finding import Encounter
from app.services.findings import build_findings
from app.services.routing import choices_for, claim
from tests.em_reports import em_at

SERVICE_DATE = date(2026, 11, 17)
BILLED = (Code("99305", "CPT"), Code("S72.001D", "ICD-10"))
ATTENDING = "I am his attending physician for this stay and oversee his care here."
PRIMARY = "I will follow her as the physician primarily responsible for this admission."
DISCUSSED = "I discussed the plan with the attending, Dr. Avery Quillfeather."
MEDICARE = Encounter("31", SERVICE_DATE, True, "medicare", True, "Dorian Quellmont")


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _modifier(icd, encounter: Encounter | None, principal: str, *found: str):
    suggestion = ModifierSuggestion(modifier="AI", reason="Principal physician of record.", evidence=list(found))
    modifiers = [suggestion.model_copy(update={"found": list(found)})]
    em = em_at("99305", "Moderate", modifiers=modifiers, principal_physician_quote=principal)
    findings = build_findings(ReviewReport(em=em), BILLED, icd, encounter=encounter)
    return next(item for item in findings if item.kind == "modifier"), findings


@pytest.mark.parametrize("principal", [ATTENDING, PRIMARY])
def test_ai_is_added_for_a_medicare_physician_the_read_shows_is_the_principal_physician(icd, principal):
    item, findings = _modifier(icd, MEDICARE, principal, principal)
    assert (item.action, item.code_before, item.code_after, item.default_choice) == (
        "add",
        "99305",
        "99305-AI",
        "accept",
    )
    assert "99305-AI" in [code.label() for code in claim(BILLED, findings, choices_for(findings, {}))]


@pytest.mark.parametrize(
    ("encounter", "principal"),
    [
        (Encounter("31", SERVICE_DATE, True, "commercial", True, "Dorian Quellmont"), ATTENDING),
        (Encounter("31", SERVICE_DATE, True, None, True, "Dorian Quellmont"), ATTENDING),
        (Encounter("31", SERVICE_DATE, True, "medicare", False, "Imara Coldbrook"), ATTENDING),
        (MEDICARE, ""),
        (MEDICARE, "   "),
        (None, ATTENDING),
    ],
)
def test_ai_without_its_payer_physician_or_checked_quote_is_a_review_item_that_keeps_the_claim(
    icd, encounter, principal
):
    item, findings = _modifier(icd, encounter, principal, ATTENDING)
    assert (item.action, item.code_after, item.default_choice) == ("review", None, "keep")
    assert item.reasoning.startswith("Bodha does not add modifier AI to 99305. Modifier AI needs a Medicare")
    assert "99305-AI" not in [code.label() for code in claim(BILLED, findings, choices_for(findings, {}))]


def test_a_quote_naming_another_physician_the_attending_does_not_add_ai(icd):
    item, _ = _modifier(icd, MEDICARE, "", DISCUSSED)
    assert (item.action, item.default_choice) == ("review", "keep")


def test_a_principal_physician_quote_the_note_does_not_hold_is_dropped():
    em = em_at("99305", "Moderate", principal_physician_quote=ATTENDING)

    assert verified_em(em, f"Initial nursing facility visit. {ATTENDING}").principal_physician_quote == ATTENDING
    assert verified_em(em, "Initial nursing facility visit.").principal_physician_quote == ""
