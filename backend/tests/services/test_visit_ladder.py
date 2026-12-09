import pytest

from app.services.level_card import visit_ladder, visit_ladder_for

OFFICE_ESTABLISHED = ["99211", "99212", "99213", "99214", "99215"]
NURSING_SUBSEQUENT = ["99307", "99308", "99309", "99310"]
HOSPITAL_SUBSEQUENT = ["99231", "99232", "99233"]
MDM_STEPS = ["Straightforward", "Low", "Moderate", "High"]


def _codes(ladder: dict | None) -> list[str]:
    assert ladder is not None
    return [level["code"] for level in ladder["levels"]]


@pytest.mark.parametrize("suggested", ["99213", "99215", "98006", "99201", None])
def test_the_ladder_of_a_billed_visit_code_is_its_own_family_whatever_the_suggestion(suggested):
    assert _codes(visit_ladder_for("99214", suggested)) == OFFICE_ESTABLISHED


def test_a_suggestion_of_another_family_leaves_the_ladder_on_the_billed_family():
    assert _codes(visit_ladder_for("99214", "99309")) == OFFICE_ESTABLISHED
    assert _codes(visit_ladder_for("99310", "99214")) == NURSING_SUBSEQUENT


def test_the_suggestion_gives_the_ladder_only_when_the_billed_code_has_none():
    assert _codes(visit_ladder_for(None, "99309")) == NURSING_SUBSEQUENT
    assert _codes(visit_ladder_for("99499", "99214")) == OFFICE_ESTABLISHED
    assert _codes(visit_ladder_for("99291", "99233")) == HOSPITAL_SUBSEQUENT
    assert visit_ladder_for(None, "98006") is None
    assert visit_ladder_for(None, None) is None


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
