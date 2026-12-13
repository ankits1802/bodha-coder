import pytest

from app.codes.mdm import (
    CONVENTION_RISK_KINDS,
    ELEMENT_NAMES,
    ELEMENT_NEEDS,
    ELEMENTS,
    PROBLEM_CATEGORIES,
    PROBLEM_LEVELS,
    RISK_KINDS,
    RISK_LEVELS,
    DataCounts,
    data_level,
    mdm_level,
    problems_level,
    risk_level,
)


@pytest.mark.parametrize(
    ("addressed", "assessed_only", "level"),
    [
        (["self_limited"], [], "Straightforward"),
        (["self_limited", "self_limited"], [], "Low"),
        (["stable_chronic"], [], "Low"),
        (["stable_chronic", "stable_chronic"], [], "Moderate"),
        (["acute_uncomplicated", "stable_acute"], [], "Low"),
        (["chronic_progressing"], [], "Moderate"),
        (["undiagnosed_uncertain"], [], "Moderate"),
        (["threat_to_life"], [], "High"),
        (["chronic_severe", "stable_chronic"], [], "High"),
        ([], ["stable_chronic", "stable_chronic"], "Low"),
        ([], ["chronic_progressing"], "Low"),
        ([], ["self_limited"], "Straightforward"),
        (["stable_chronic"], ["stable_chronic"], "Low"),
        (["self_limited"], ["threat_to_life"], "Low"),
        ([], [], None),
    ],
)
def test_problems_follow_the_ama_table_and_problems_without_a_plan_count_as_one_low_problem_at_most(
    addressed, assessed_only, level
):
    assert problems_level(addressed, assessed_only) == level


@pytest.mark.parametrize(
    ("counts", "level"),
    [
        (DataCounts(), "Straightforward"),
        (DataCounts(tests=1), "Straightforward"),
        (DataCounts(tests=2), "Low"),
        (DataCounts(tests=1, notes=1), "Low"),
        (DataCounts(historian=True), "Low"),
        (DataCounts(notes=1, historian=True), "Low"),
        (DataCounts(tests=2, historian=True), "Moderate"),
        (DataCounts(tests=3), "Moderate"),
        (DataCounts(interpretation=True), "Moderate"),
        (DataCounts(discussion=True), "Moderate"),
        (DataCounts(tests=3, interpretation=True), "High"),
        (DataCounts(interpretation=True, discussion=True), "High"),
        (DataCounts(tests=2, discussion=True), "Moderate"),
    ],
)
def test_data_is_counted_by_the_categories_of_the_ama_table(counts, level):
    assert data_level(counts) == level


def test_risk_is_the_highest_level_of_the_management_documented():
    assert risk_level([]) == "Straightforward"
    assert risk_level(["Low", "Moderate", "Low"]) == "Moderate"
    assert risk_level(["High", "Low"]) == "High"


@pytest.mark.parametrize(
    ("problems", "data", "risk", "level"),
    [
        ("Moderate", "Straightforward", "Low", "Low"),
        ("Low", "Low", "Straightforward", "Low"),
        ("Moderate", "Straightforward", "Moderate", "Moderate"),
        ("High", "Moderate", "High", "High"),
        ("Low", "Straightforward", "Straightforward", "Straightforward"),
        (None, "High", "High", None),
    ],
)
def test_the_mdm_level_needs_a_counted_problem_and_two_of_three_elements(problems, data, risk, level):
    assert mdm_level(problems, data, risk) == level


def test_every_category_and_kind_has_a_level_and_every_element_level_has_its_need():
    assert set(PROBLEM_LEVELS) == set(PROBLEM_CATEGORIES)
    assert set(RISK_LEVELS) == set(RISK_KINDS)
    assert RISK_LEVELS["prescription_drug"] == "Moderate"
    assert RISK_LEVELS["otc_drug"] == "Low"
    assert RISK_LEVELS["hospitalization"] == "High"
    for element in ELEMENTS:
        assert set(ELEMENT_NEEDS[element]) == {"Straightforward", "Low", "Moderate", "High"}


def test_the_2024_table_rows_and_the_practice_conventions_have_their_levels():
    assert problems_level(["acute_uncomplicated_inpatient"]) == "Low"
    assert problems_level(["multiple_morbidities_intensive"]) == "High"
    assert [RISK_LEVELS[kind] for kind in ("iv_fluids", "medication_review", "referral")] == ["Low", "Low", "Low"]
    assert RISK_LEVELS["chronic_wound_debridement"] == "High"
    assert "multiple_morbidities_intensive" not in RISK_KINDS
    assert {"iv_fluids", "medication_review", "referral", "chronic_wound_debridement"} == CONVENTION_RISK_KINDS


def test_the_three_elements_carry_the_names_of_the_cpt_table_columns():
    assert ELEMENT_NAMES == {
        "problems": "Number and Complexity of Problems Addressed",
        "data": "Amount and/or Complexity of Data to be Reviewed and Analyzed",
        "risk": "Risk of Complications and/or Morbidity or Mortality of Patient Management",
    }
