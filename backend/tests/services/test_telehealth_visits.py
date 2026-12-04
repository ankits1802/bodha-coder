from datetime import date

import pytest

from app.ai.contracts import EmReview, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.codes.icd import load_catalog
from app.services.finding import Encounter, Finding
from app.services.findings import build_findings
from tests.em_reports import em_at, time_statement, timed_em

SERVICE_DATE = date(2026, 10, 20)


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _visit(icd, billed: str, em: EmReview, place: str) -> Finding:
    codes = parse_code_list(billed).codes
    return build_findings(ReviewReport(em=em), codes, icd, encounter=Encounter(place, SERVICE_DATE))[0]


def test_a_resident_seen_by_video_keeps_the_nursing_facility_family(icd):
    em = em_at("99214", "Moderate", justification="Moderate MDM.")
    visit = _visit(icd, "99309, J44.1", em, "02")
    assert (visit.action, visit.code_before, visit.code_after) == ("keep", "99309", "99309")
    assert "Telehealth keeps the family of the patient's setting: 99309 was billed" in visit.reasoning


def test_the_nursing_facility_level_follows_the_mdm_or_the_time_of_the_answer(icd):
    high = em_at("99215", "High", justification="High MDM.")
    assert _visit(icd, "99309, J44.1", high, "02").code_after == "99310"
    timed = timed_em("99214", 35)
    assert _visit(icd, "99310, J44.1", timed, "10").code_after == "99309"


def test_a_time_below_the_settings_lowest_code_keeps_the_family_by_mdm_not_an_office_code(icd):
    em = em_at("99214", "Moderate", basis="Time", time_minutes=20, time_quote=time_statement(20))
    visit = _visit(icd, "99305, J44.1", em, "02")
    assert (visit.action, visit.code_before, visit.code_after) == ("keep", "99305", "99305")


def test_an_in_person_place_or_an_answer_outside_the_office_families_is_left_as_given(icd):
    em = em_at("99214", "Moderate")
    assert _visit(icd, "99309, J44.1", em, "32").action == "replace"
    home = em_at("99349", "Moderate")
    assert _visit(icd, "99309, J44.1", home, "02").code_after == "99349"
    assert _visit(icd, "99214, J44.1", em, "10").action == "keep"


def test_without_an_encounter_the_read_is_unchanged(icd):
    em = em_at("99214", "Moderate")
    findings = build_findings(ReviewReport(em=em), parse_code_list("99309, J44.1").codes, icd)
    assert findings[0].action == "replace"
