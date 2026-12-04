import pytest

from app.codes.em import higher_em, level_of, minutes_needed, step_up


@pytest.mark.parametrize(
    ("code", "mdm", "minutes"),
    [("99309", "Moderate", 30), ("99307", "Straightforward", 10), ("99310", "High", 45), ("99315", "", 0)],
)
def test_a_level_knows_its_mdm_and_the_minutes_it_needs(code, mdm, minutes):
    level = level_of(code)
    assert level is not None and level.mdm == mdm
    assert minutes_needed(code) == minutes


def test_a_code_outside_the_families_has_no_level():
    assert (level_of("G0439"), minutes_needed("G0439"), step_up("G0439")) == (None, None, None)


@pytest.mark.parametrize(
    ("code", "steps", "expected"),
    [("99308", 1, "99309"), ("99307", 2, "99309"), ("99310", 1, None), ("99213", -1, "99212")],
)
def test_step_up_moves_within_the_family(code, steps, expected):
    assert step_up(code, steps) == expected


@pytest.mark.parametrize(
    ("first", "second", "higher"),
    [
        ("99308", "99309", "99309"),
        ("99309", "99308", "99309"),
        ("99308", None, "99308"),
        (None, "99214", "99214"),
        ("99308", "99214", "99308"),
        (None, None, None),
    ],
)
def test_the_higher_of_two_codes_of_one_family(first, second, higher):
    assert higher_em(first, second) == higher
