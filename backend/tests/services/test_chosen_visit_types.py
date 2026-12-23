from datetime import date

import pytest

from app.ai.contracts import EmReview, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.codes.icd import load_catalog
from app.services.finding import Encounter, Finding
from app.services.findings import build_findings
from tests.em_reports import em_at, time_statement, timed_em

SERVICE_DATE = date(2026, 11, 5)
NURSING_FACILITY = "31"
INITIAL = "Initial visit"
INITIAL_REASON = "The note's visit type is Initial visit, so the visit is coded as nursing facility, initial."


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _visit(icd, billed: str, em: EmReview, encounter: Encounter | None) -> Finding:
    return build_findings(ReviewReport(em=em), parse_code_list(billed).codes, icd, encounter=encounter)[0]


def _encounter(visit_type: str, source: str, place: str = NURSING_FACILITY) -> Encounter:
    return Encounter(place, SERVICE_DATE, visit_type=visit_type, visit_type_source=source)


def test_an_initial_visit_a_person_chose_keeps_the_initial_family_when_the_reading_answers_subsequent(icd):
    visit = _visit(icd, "", em_at("99309", "Moderate"), _encounter(INITIAL, "person"))
    assert (visit.action, visit.code_before, visit.code_after) == ("add", None, "99305")
    assert visit.reasoning.startswith(INITIAL_REASON)


def test_a_level_read_by_time_moves_by_the_initial_familys_times(icd):
    visit = _visit(icd, "", timed_em("99309", 52), _encounter(INITIAL, "person"))
    assert (visit.action, visit.code_after) == ("add", "99306")


def test_the_upload_setting_binds_the_family_when_the_billed_visit_code_agrees_with_it(icd):
    visit = _visit(icd, "99306, I10", em_at("99309", "Moderate"), _encounter(INITIAL, "setting"))
    assert (visit.action, visit.code_before, visit.code_after) == ("lower", "99306", "99305")


def test_a_setting_the_billed_code_contradicts_or_a_visit_type_taken_from_the_billed_code_binds_nothing(icd):
    em = em_at("99309", "Moderate")
    default = _visit(icd, "99306, I10", em, _encounter("Established patient", "setting"))
    from_code = _visit(icd, "99306, I10", em, _encounter(INITIAL, "billed_code"))
    unbilled = _visit(icd, "", em, _encounter(INITIAL, "setting"))
    assert (default.action, default.code_after) == ("replace", "99309")
    assert (from_code.action, from_code.code_after) == ("replace", "99309")
    assert (unbilled.action, unbilled.code_after) == ("add", "99309")


def test_a_new_patient_a_person_chose_keeps_the_new_patient_office_family(icd):
    visit = _visit(icd, "", em_at("99214", "Moderate"), _encounter("New patient", "person", "11"))
    assert (visit.action, visit.code_after) == ("add", "99204")


def test_without_an_encounter_or_its_visit_type_the_reading_is_unchanged(icd):
    em = em_at("99309", "Moderate")
    assert _visit(icd, "", em, None).code_after == "99309"
    assert _visit(icd, "", em, Encounter(NURSING_FACILITY, SERVICE_DATE)).code_after == "99309"


@pytest.mark.parametrize(
    ("mdm", "minutes", "supported"),
    [("Moderate", 40, "99204"), ("Low", 40, "99203"), ("Low", 50, "99204"), ("Straightforward", 40, "99203")],
)
def test_a_changed_family_takes_the_higher_of_the_verified_time_and_decision_making(icd, mdm, minutes, supported):
    em = em_at("99215", mdm, basis="Time", time_minutes=minutes, time_quote=time_statement(minutes))
    visit = _visit(icd, "", em, _encounter("New patient", "person", "11"))
    assert (visit.action, visit.code_after) == ("add", supported)
