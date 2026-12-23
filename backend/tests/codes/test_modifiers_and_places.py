from datetime import date

import pytest

from app.codes.modifiers import allowed_modifiers, modifier_meaning
from app.codes.places import SETTING_BY_PLACE, setting_for
from app.codes.telehealth import setting_family_code

JANUARY_2027 = date(2027, 1, 4)
DECEMBER_2026 = date(2026, 12, 31)


@pytest.mark.parametrize("code", ["99304", "99305", "99306", "99221", "99222", "99223"])
def test_ai_goes_on_the_initial_facility_and_hospital_visits(code):
    assert "AI" in allowed_modifiers(code)


@pytest.mark.parametrize("code", ["99309", "99233", "99214", "99497"])
def test_ai_never_goes_on_a_subsequent_office_or_procedure_code(code):
    assert modifier_meaning(code, "AI") is None


def test_split_or_shared_is_a_facility_modifier():
    assert modifier_meaning("99233", "FS") is not None
    assert modifier_meaning("99291", "FS") is not None
    assert modifier_meaning("99309", "FS") is not None
    assert modifier_meaning("99214", "FS") is None
    assert modifier_meaning("99349", "FS") is None


def test_33_goes_on_advance_care_planning_and_gv_gw_on_visits_and_procedures():
    assert modifier_meaning("99497", "33") is not None
    assert modifier_meaning("99498", "33") is not None
    assert modifier_meaning("96127", "33") is None
    assert modifier_meaning("99309", "GV") is not None
    assert modifier_meaning("99309", "GW") is not None
    assert modifier_meaning("71046", "GW") is not None


def test_b1_b2_bb_and_bc_start_with_2027_dates_of_service():
    assert modifier_meaning("99214", "B1", service_date=DECEMBER_2026) is None
    assert modifier_meaning("99214", "B1") is None
    assert modifier_meaning("99214", "B1", service_date=JANUARY_2027) is not None
    assert modifier_meaning("99349", "B2", service_date=JANUARY_2027) is not None
    assert modifier_meaning("99309", "B1", service_date=JANUARY_2027) is None
    assert modifier_meaning("99309", "BB", service_date=JANUARY_2027) is not None
    assert modifier_meaning("99309", "BC", service_date=DECEMBER_2026) is None


@pytest.mark.parametrize(
    ("place", "setting"),
    [
        ("14", "home"),
        ("33", "home"),
        ("55", "home"),
        ("19", "office"),
        ("54", "nursing_facility"),
        ("56", "nursing_facility"),
        ("31", "nursing_facility"),
        ("02", "telehealth"),
    ],
)
def test_the_added_places_of_service_have_a_care_setting(place, setting):
    assert setting_for(place) == setting


def test_every_place_bodha_knows_is_listed_once():
    assert sorted(SETTING_BY_PLACE) == [
        "02",
        "10",
        "11",
        "12",
        "13",
        "14",
        "19",
        "21",
        "22",
        "23",
        "31",
        "32",
        "33",
        "54",
        "55",
        "56",
    ]


@pytest.mark.parametrize(
    ("billed", "supported", "answer", "kept"),
    [
        ("99309", "99214", ("Moderate", None, False), "99309"),
        ("99309", "99213", ("Low", None, False), "99308"),
        ("99305", "99204", ("Moderate", None, False), "99305"),
        ("99308", "99214", ("Low", 35, True), "99309"),
        ("99310", "99215", ("High", 40, True), "99310"),
        ("99232", "99215", ("High", None, False), "99233"),
        ("99214", "99213", ("Low", None, False), None),
        ("99309", "99349", ("Moderate", None, False), None),
        (None, "99214", ("Moderate", None, False), None),
    ],
)
def test_telehealth_keeps_the_family_of_the_billed_setting(billed, supported, answer, kept):
    mdm, minutes, by_time = answer
    assert setting_family_code(billed, supported, mdm=mdm, minutes=minutes, by_time=by_time) == kept
