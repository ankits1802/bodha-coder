import pytest

from app.codes.billing_codes import is_known_cpt, parse_code_list
from app.codes.prolonged import (
    VisitTime,
    prolonged_code_for,
    prolonged_problem,
    prolonged_units,
    prolonged_units_due,
)


@pytest.mark.parametrize(
    ("visit", "minutes", "units"),
    [
        ("99205", 74, 0),
        ("99205", 75, 1),
        ("99205", 89, 1),
        ("99205", 90, 2),
        ("99205", 104, 2),
        ("99205", 105, 3),
        ("99215", 54, 0),
        ("99215", 55, 1),
        ("99215", 69, 1),
        ("99215", 70, 2),
        ("99215", 85, 3),
        ("99214", 90, 0),
        (None, 90, 0),
        ("99215", None, 0),
    ],
)
def test_99417_starts_at_75_minutes_with_99205_and_55_with_99215_then_every_full_15(visit, minutes, units):
    assert prolonged_units("99417", visit, minutes) == units


@pytest.mark.parametrize(
    ("visit", "first_unit"),
    [("99245", 70), ("99345", 90), ("99350", 75), ("99483", 75)],
)
def test_99417_also_follows_the_cpt_consult_home_and_cognitive_care_codes(visit, first_unit):
    assert prolonged_units("99417", visit, first_unit - 1) == 0
    assert prolonged_units("99417", visit, first_unit) == 1
    assert prolonged_units("99417", visit, first_unit + 15) == 2


@pytest.mark.parametrize(
    ("visit", "first_unit"),
    [("99223", 90), ("99233", 65), ("99236", 100), ("99255", 95), ("99306", 65), ("99310", 60)],
)
def test_99418_starts_15_minutes_after_the_cpt_time_of_the_facility_code(visit, first_unit):
    assert prolonged_units("99418", visit, first_unit - 1) == 0
    assert prolonged_units("99418", visit, first_unit) == 1
    assert prolonged_units("99418", visit, first_unit + 14) == 1
    assert prolonged_units("99418", visit, first_unit + 15) == 2


@pytest.mark.parametrize(
    ("add_on", "visit", "first_unit"),
    [
        ("G2212", "99205", 89),
        ("G2212", "99215", 69),
        ("G2212", "99483", 100),
        ("G0316", "99223", 90),
        ("G0316", "99233", 65),
        ("G0316", "99236", 110),
        ("G0317", "99306", 95),
        ("G0317", "99310", 85),
        ("G0318", "99345", 140),
        ("G0318", "99350", 110),
    ],
)
def test_medicare_prolonged_codes_follow_the_mln006764_table(add_on, visit, first_unit):
    assert prolonged_units(add_on, visit, first_unit - 1) == 0
    assert prolonged_units(add_on, visit, first_unit) == 1
    assert prolonged_units(add_on, visit, first_unit + 15) == 2


def test_a_medicare_prolonged_code_never_goes_with_another_family():
    assert prolonged_units("G0317", "99223", 200) == 0
    assert prolonged_units("G0316", "99310", 200) == 0
    assert prolonged_units("G2212", "99350", 200) == 0


@pytest.mark.parametrize(
    ("visit", "medicare", "code"),
    [
        ("99215", True, "G2212"),
        ("99483", True, "G2212"),
        ("99233", True, "G0316"),
        ("99310", True, "G0317"),
        ("99350", True, "G0318"),
        ("99255", True, None),
        ("99215", False, "99417"),
        ("99350", False, "99417"),
        ("99310", False, "99418"),
        ("99236", False, "99418"),
        ("99214", False, None),
        (None, True, None),
    ],
)
def test_the_prolonged_code_follows_the_visit_and_the_payer(visit, medicare, code):
    assert prolonged_code_for(visit, medicare=medicare) == code


def test_99417_and_99418_are_codes_bodha_accepts_although_medicare_does_not_pay_them():
    assert is_known_cpt("99417")
    assert is_known_cpt("99418")
    assert all(is_known_cpt(code) for code in ("G2212", "G0316", "G0317", "G0318"))
    parsed = parse_code_list("99310, 99418x2, I10")
    assert parsed.invalid == ()
    assert [(code.code, code.units) for code in parsed.codes] == [("99310", 1), ("99418", 2), ("I10", 1)]


def test_only_a_level_chosen_by_time_earns_prolonged_units():
    assert prolonged_units_due("99417", VisitTime("99215", True, 70)) == 2
    assert prolonged_units_due("99417", VisitTime("99215", False, 70)) == 0
    assert prolonged_units_due("G0317", VisitTime("99310", True, 100)) == 2


def test_a_supported_prolonged_service_has_no_problem():
    assert prolonged_problem("99417", 2, VisitTime("99215", True, 70)) is None
    assert prolonged_problem("99417", 1, VisitTime("99205", True, 75)) is None
    assert prolonged_problem("G2212", 1, VisitTime("99215", True, 72)) is None
    assert prolonged_problem("G0317", 1, VisitTime("99310", True, 92)) is None


@pytest.mark.parametrize("visit", ["99214", "99204", "99244", "99349", None])
def test_99417_goes_only_with_its_listed_visit_codes(visit):
    problem = prolonged_problem("99417", 1, VisitTime(visit, True, 120))
    assert problem is not None
    assert problem.startswith("99417 is reported only with 99205, 99215, 99245, 99345, 99350 or 99483")


def test_g0317_goes_only_with_the_highest_nursing_facility_levels():
    assert prolonged_problem("G0317", 1, VisitTime("99309", True, 120)) == (
        "G0317 is reported only with 99306 or 99310, not with 99309."
    )


def test_99417_is_never_reported_with_a_level_set_by_medical_decision_making():
    problem = prolonged_problem("99417", 1, VisitTime("99215", False, 70))
    assert problem == "99417 needs a visit level chosen by documented total time, not by medical decision making."
    assert prolonged_problem("99417", 1, VisitTime("99215", True, None)) == problem


def test_time_short_of_the_first_unit_is_named():
    assert prolonged_problem("99417", 1, VisitTime("99215", True, 54)) == (
        "54 minutes is short of the 55 minutes 99417 needs with 99215."
    )
    assert prolonged_problem("G2212", 1, VisitTime("99215", True, 60)) == (
        "60 minutes is short of the 69 minutes G2212 needs with 99215."
    )
    assert prolonged_problem("G0317", 1, VisitTime("99310", True, 80)) == (
        "80 minutes is short of the 85 minutes G0317 needs with 99310."
    )


def test_units_must_match_the_full_15_minute_periods():
    assert prolonged_problem("99417", 1, VisitTime("99215", True, 70)) == (
        "70 minutes with 99215 is 2 units of 99417, not 1."
    )
    assert prolonged_problem("99417", 3, VisitTime("99205", True, 89)) == (
        "89 minutes with 99205 is 1 unit of 99417, not 3."
    )


def test_a_code_that_is_not_prolonged_service_is_refused():
    with pytest.raises(ValueError, match="99214 is not a prolonged service code"):
        prolonged_problem("99214", 1, VisitTime("99215", True, 70))
