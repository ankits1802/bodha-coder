import pytest

from app.codes.em import EM_FAMILIES, code_by_mdm, code_by_time, highest_supported, lower_em, mdm_by_two_of_three

FAMILIES = {family.id: family for family in EM_FAMILIES}


@pytest.mark.parametrize(
    ("elements", "level"),
    [
        (("Moderate", "Low", "Low"), "Low"),
        (("Moderate", "Low", "Moderate"), "Moderate"),
        (("High", "Straightforward", "Low"), "Low"),
    ],
)
def test_the_mdm_level_is_the_one_two_elements_reach(elements, level):
    assert mdm_by_two_of_three(*elements) == level


@pytest.mark.parametrize(
    ("code", "mdm", "minutes", "ceiling"),
    [
        ("99309", "Low", None, "99308"),
        ("99309", "Moderate", None, "99309"),
        ("99309", "Low", 35, "99309"),
        ("99215", "Moderate", None, "99214"),
        ("99215", "Moderate", 45, "99215"),
        ("99215", None, 25, "99213"),
        ("99309", None, None, None),
        ("G0439", "High", None, None),
    ],
)
def test_the_highest_supported_code_takes_the_better_of_mdm_and_time(code, mdm, minutes, ceiling):
    assert highest_supported(code, mdm=mdm, minutes=minutes) == ceiling


def test_a_family_without_mdm_levels_has_no_code_by_mdm():
    assert code_by_mdm(FAMILIES["critical_care"], "High") is None
    assert code_by_mdm(FAMILIES["nursing_discharge"], "Low") is None


@pytest.mark.parametrize(("minutes", "code"), [(20, "99315"), (30, "99315"), (31, "99316")])
def test_discharge_time_reads_or_less_and_over(minutes, code):
    assert code_by_time(FAMILIES["nursing_discharge"], minutes) == code


@pytest.mark.parametrize(
    ("first", "second", "lower"),
    [("99309", "99308", "99308"), ("99308", "99309", "99308"), ("99214", "99308", "99214"), ("99214", None, "99214")],
)
def test_the_lower_code_is_taken_only_within_one_family(first, second, lower):
    assert lower_em(first, second) == lower
