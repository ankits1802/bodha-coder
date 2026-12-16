from datetime import date

import pytest

from app.ai.contracts import ReviewReport
from app.codes.billing_codes import parse_code_list
from app.services.finding import Encounter
from app.services.finding_impacts import ClaimContext, amount_changes
from app.services.findings import build_findings
from app.services.routing import choices_for, claim, place
from tests.em_reports import em_at

SERVICE_DAY = date(2026, 11, 25)
OFFICE_99213 = 95.19


def _read(icd_catalog, billed: str):
    codes = parse_code_list(billed).codes
    icd = icd_catalog.for_service_date(SERVICE_DAY)
    report = ReviewReport(em=em_at("99213", "Low"))
    findings = build_findings(report, codes, icd, encounter=Encounter("11", SERVICE_DAY))
    return codes, findings, next(item for item in findings if item.key == "em")


def _claim(codes, findings, decided: dict[str, str]) -> list[str]:
    return [code.label() for code in claim(codes, findings, choices_for(findings, decided))]


def test_a_visit_the_note_supports_beside_a_billed_procedure_waits_for_the_coder(icd_catalog):
    codes, findings, visit = _read(icd_catalog, "20610, M17.11")

    assert (visit.action, visit.code_before, visit.code_after, visit.default_choice) == ("add", None, "99213", "keep")
    assert visit.reasoning.endswith("accepting adds 99213-25.")
    assert _claim(codes, findings, {}) == ["20610", "M17.11"]
    placed = place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.reason) == ("coder", "code_changes")


def test_an_accepted_visit_joins_the_procedure_with_modifier_25_and_its_price_shows(icd_catalog):
    codes, findings, _ = _read(icd_catalog, "20610, M17.11")

    assert _claim(codes, findings, {"em": "accept"}) == ["99213-25", "20610", "M17.11"]
    changes = amount_changes(ClaimContext(codes, findings, choices_for(findings, {}), "11", SERVICE_DAY))
    assert changes["em"] == pytest.approx(OFFICE_99213)


def test_without_a_billed_procedure_the_supported_visit_is_still_added_by_default(icd_catalog):
    codes, findings, visit = _read(icd_catalog, "M17.11")

    assert (visit.action, visit.default_choice) == ("add", "accept")
    assert _claim(codes, findings, {}) == ["99213", "M17.11"]


def test_a_visit_add_on_billed_without_its_visit_is_not_a_procedure(icd_catalog):
    codes, findings, visit = _read(icd_catalog, "G2211, I10")

    assert (visit.action, visit.default_choice) == ("add", "accept")
    assert _claim(codes, findings, {}) == ["99213", "G2211", "I10"]
