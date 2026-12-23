import pytest

from app.codes.em import visit_type_family_code


@pytest.mark.parametrize(
    ("code", "visit_type", "kept"),
    [
        ("99309", "Initial visit", "99305"),
        ("99307", "Initial visit", "99304"),
        ("99308", "Initial visit", "99304"),
        ("99310", "Initial visit", "99306"),
        ("99304", "Subsequent visit", "99308"),
        ("99213", "New patient", "99203"),
        ("99204", "Established patient", "99214"),
        ("99232", "Initial visit", "99222"),
        ("99349", "New patient", "99344"),
    ],
)
def test_a_code_of_the_other_visit_type_moves_to_the_same_level_of_its_sibling_family(code, visit_type, kept):
    assert visit_type_family_code(code, visit_type, minutes=None, by_time=False) == kept


@pytest.mark.parametrize(
    ("code", "visit_type"),
    [
        ("99305", "Initial visit"),
        ("99309", "Established patient"),
        ("99211", "New patient"),
        ("99291", "Initial visit"),
        ("99238", "Initial visit"),
        ("99243", "New patient"),
        ("G0439", "Initial visit"),
    ],
)
def test_a_code_already_of_the_visit_type_or_without_a_sibling_family_is_left_alone(code, visit_type):
    assert visit_type_family_code(code, visit_type, minutes=None, by_time=False) is None


def test_a_level_chosen_by_time_moves_to_the_higher_of_its_time_and_its_mdm_in_the_sibling_family():
    assert visit_type_family_code("99309", "Initial visit", minutes=52, by_time=True) == "99306"
    assert visit_type_family_code("99309", "Initial visit", minutes=20, by_time=True) == "99305"
    assert visit_type_family_code("99215", "New patient", minutes=40, by_time=True) == "99205"
