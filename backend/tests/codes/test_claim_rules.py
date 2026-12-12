import pytest

from app.codes.billing_codes import parse_code_list
from app.codes.claim_rules import claim_flags, prolonged_without_visit


def _flags(text: str, place: str = "11") -> list[tuple]:
    return [(flag.rule, flag.severity, flag.codes) for flag in claim_flags(parse_code_list(text).codes, place)]


def _alone(text: str) -> tuple | None:
    flag = prolonged_without_visit(parse_code_list(text).codes)
    return None if flag is None else (flag.rule, flag.severity, flag.codes)


def test_prolonged_time_without_one_of_its_visit_codes_on_the_claim_is_a_denial():
    assert _alone("99214, 99417, I10") == ("prolonged_without_visit", "denial", ("99417",))
    assert _alone("99214, G2212, I10") == ("prolonged_without_visit", "denial", ("G2212",))
    assert _alone("99309, G0317, I10") == ("prolonged_without_visit", "denial", ("G0317",))
    assert _alone("99417") == ("prolonged_without_visit", "denial", ("99417",))


def test_prolonged_time_beside_any_of_its_visit_codes_raises_nothing():
    assert _alone("99215, 99417x2, I10") is None
    assert _alone("99245, 99417x2, I10") is None
    assert _alone("99350, 99417, I10") is None
    assert _alone("99483, 99417, F03.90") is None
    assert _alone("99310, G0317, I10") is None
    assert _alone("99223, 99418, I10") is None
    assert _alone("99205, G2212, G2211, I10") is None
    assert _alone("99214, 20610, I10") is None


@pytest.mark.parametrize("place", ["31", "32", "54", "56", "02", "10"])
def test_nursing_facility_codes_belong_to_the_facility_places_and_telehealth(place):
    assert _flags("99309, I10", place) == []


@pytest.mark.parametrize("place", ["11", "12", "13", "21", "33"])
def test_nursing_facility_codes_anywhere_else_are_a_denial(place):
    assert _flags("99309, I10", place) == [("family_place", "denial", ("99309",))]


@pytest.mark.parametrize("place", ["12", "13", "14", "33", "55", "02", "10"])
def test_home_or_residence_codes_belong_to_the_residence_places(place):
    assert _flags("99349, I10", place) == []


def test_home_or_residence_codes_are_not_used_in_a_nursing_facility():
    assert _flags("99349, I10", "32") == [("family_place", "denial", ("99349",))]
    assert _flags("99349, I10", "11") == [("family_place", "denial", ("99349",))]


def test_transitional_care_includes_its_face_to_face_visit():
    assert _flags("99496, 99214, I50.32") == [("tcm_visit_billed", "risk", ("99496", "99214"))]
    assert _flags("99495, I50.32") == []


def test_transitional_care_is_for_a_patient_back_in_the_community():
    assert _flags("99495, I50.32", "32") == [("tcm_place", "risk", ("99495",))]
    assert _flags("99495, I50.32", "13") == []


def test_a_visit_billed_with_advance_care_planning_needs_modifier_25():
    assert _flags("99309, 99497, Z71.89", "32") == [("acp_visit_without_25", "risk", ("99309",))]
    assert _flags("99309-25, 99497, 99498, Z71.89", "32") == []
    assert _flags("99497, Z71.89", "32") == []
    assert _flags("99309, I10", "32") == []
