from datetime import date

import pytest

from app.ai.contracts import EmReview, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.codes.icd import load_catalog
from app.services.finding import Encounter, Finding
from app.services.findings import build_findings

SERVICE_DATE = date(2026, 10, 20)


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _visit(icd, billed: str, em: EmReview, place: str) -> Finding:
    codes = parse_code_list(billed).codes
    return build_findings(ReviewReport(em=em), codes, icd, encounter=Encounter(place, SERVICE_DATE))[0]


def test_a_resident_seen_by_video_keeps_the_nursing_facility_family(icd):
    em = EmReview(code="99214", mdm_level="Moderate", justification="Moderate MDM.")
    visit = _visit(icd, "99309, J44.1", em, "02")
    assert (visit.action, visit.code_before, visit.code_after) == ("keep", "99309", "99309")
    assert "Telehealth keeps the family of the patient's setting: 99309 was billed" in visit.reasoning


def test_the_nursing_facility_level_follows_the_mdm_or_the_time_of_the_answer(icd):
    high = EmReview(code="99215", mdm_level="High", justification="High MDM.")
    assert _visit(icd, "99309, J44.1", high, "02").code_after == "99310"
    timed = EmReview(code="99214", basis="Time", mdm_level="Low", time_minutes=35)
    assert _visit(icd, "99308, J44.1", timed, "10").code_after == "99309"


def test_an_in_person_place_or_an_answer_outside_the_office_families_is_left_as_given(icd):
    em = EmReview(code="99214", mdm_level="Moderate")
    assert _visit(icd, "99309, J44.1", em, "32").action == "replace"
    home = EmReview(code="99349", mdm_level="Moderate")
    assert _visit(icd, "99309, J44.1", home, "02").code_after == "99349"
    assert _visit(icd, "99214, J44.1", em, "10").action == "keep"


def test_without_an_encounter_the_read_is_unchanged(icd):
    em = EmReview(code="99214", mdm_level="Moderate")
    findings = build_findings(ReviewReport(em=em), parse_code_list("99309, J44.1").codes, icd)
    assert findings[0].action == "replace"
