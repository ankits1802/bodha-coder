from datetime import date

from app.codes.billing_codes import parse_code_list
from app.codes.nursing_stays import EarlierVisit
from app.codes.same_day import same_day_flags

DAY = date(2026, 11, 25)
GERIATRICS = "Geriatrics"


def _flags(text: str, place: str, history, *, provider: str | None = "p1", specialty: str | None = GERIATRICS):
    codes = parse_code_list(text).codes
    flags = same_day_flags(codes, place, DAY, history, provider=provider, specialty=specialty)
    return [flag.as_json() for flag in flags]


def _visit(code: str, place: str, *, provider: str = "p1", specialty: str | None = GERIATRICS, day: date = DAY):
    return EarlierVisit(day, place, code, specialty, provider)


def test_an_initial_facility_visit_and_an_office_visit_by_one_practitioner_on_one_date_is_a_denial():
    office = _visit("99214", "11")
    assert _flags("99305, I10", "31", [office]) == [
        {"rule": "admission_same_day", "severity": "denial", "codes": ["99305"], "others": ["99214"]}
    ]
    admission = _visit("99305", "31")
    assert _flags("99214, I10", "11", [admission]) == [
        {"rule": "admission_same_day", "severity": "denial", "codes": ["99214"], "others": ["99305"]}
    ]
    assert _flags("99305, I10", "31", [_visit("99284", "23")])[0]["rule"] == "admission_same_day"


def test_an_initial_facility_visit_by_telehealth_and_an_office_visit_on_one_date_is_a_denial():
    assert _flags("99305, I10", "02", [_visit("99214", "11")]) == [
        {"rule": "admission_same_day", "severity": "denial", "codes": ["99305"], "others": ["99214"]}
    ]
    assert _flags("99214, I10", "11", [_visit("99305", "02")])[0]["rule"] == "admission_same_day"


def test_a_hospital_discharge_and_the_facility_admission_on_one_date_are_both_paid():
    assert _flags("99305, I10", "31", [_visit("99238", "21")]) == []
    assert _flags("99239, I10", "21", [_visit("99306", "32")]) == []


def test_two_visits_by_one_practitioner_or_one_specialty_group_on_one_date_are_a_risk():
    assert _flags("99309, I10", "32", [_visit("99308", "32")]) == [
        {"rule": "visit_same_day", "severity": "risk", "codes": ["99309"], "others": ["99308"]}
    ]
    colleague = _visit("99213", "11", provider="p2")
    assert _flags("99214, I10", "11", [colleague])[0]["rule"] == "visit_same_day"


def test_another_specialty_another_day_or_critical_care_raises_nothing():
    assert _flags("99214, I10", "11", [_visit("99213", "11", provider="p2", specialty="Cardiology")]) == []
    assert _flags("99214, I10", "11", [_visit("99213", "11", provider="p2", specialty=None)]) == []
    assert _flags("99214, I10", "11", [_visit("99213", "11", day=date(2026, 11, 24))]) == []
    assert _flags("99291, I10", "21", [_visit("99233", "21")]) == []
    assert _flags("99233, I10", "21", [_visit("99291", "21")]) == []
    assert _flags("20610, M17.11", "11", [_visit("99213", "11")]) == []
