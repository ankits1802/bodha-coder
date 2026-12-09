import pytest

from app.services.level_card import visit_ladder

OFFICE_ESTABLISHED = ["99211", "99212", "99213", "99214", "99215"]
MDM_STEPS = ["Straightforward", "Low", "Moderate", "High"]


def test_the_ladder_is_the_whole_family_of_the_visit_code_with_each_level_s_decision_making():
    ladder = visit_ladder("99214")

    assert ladder is not None
    assert ladder["family"] == "Office visit, established patient"
    assert [level["code"] for level in ladder["levels"]] == OFFICE_ESTABLISHED
    assert [level["mdm"] for level in ladder["levels"]] == ["Minimal", "Straightforward", "Low", "Moderate", "High"]
    assert ladder["mdm_steps"] == MDM_STEPS


def test_a_nursing_facility_visit_climbs_its_own_family():
    ladder = visit_ladder("99309")

    assert ladder is not None
    assert [level["code"] for level in ladder["levels"]] == ["99307", "99308", "99309", "99310"]


def test_a_family_ranked_by_time_alone_has_levels_without_decision_making():
    ladder = visit_ladder("99238")

    assert ladder is not None
    assert [(level["code"], level["mdm"]) for level in ladder["levels"]] == [("99238", None), ("99239", None)]


@pytest.mark.parametrize("code", [None, "", "I10", "99291"])
def test_no_ladder_without_a_visit_family_of_two_levels_or_more(code):
    assert visit_ladder(code) is None
