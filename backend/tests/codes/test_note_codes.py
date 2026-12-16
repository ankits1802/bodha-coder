import pytest

from app.codes.billing_codes import Code
from app.codes.note_codes import WrittenCode, visit_code_of, visit_codes, visit_modifiers


def written(code: str, *modifiers: str, quote: str = "") -> WrittenCode:
    return WrittenCode(code, modifiers, quote or f"CPT coded - {code}")


def test_a_note_that_states_one_visit_code_gives_it():
    assert visit_code_of([written("99306")]) == Code("99306", "CPT")


def test_the_same_visit_code_written_twice_is_still_one_code():
    found = [written("99214", quote="Level of service: 99214"), written("99214", quote="CPT coded - 99214")]

    assert visit_code_of(found) == Code("99214", "CPT")


def test_two_different_visit_codes_give_none_because_bodha_never_guesses():
    assert visit_code_of([written("99213"), written("99214")]) is None


def test_no_written_code_gives_none():
    assert visit_code_of([]) is None


def test_a_procedure_code_is_never_the_visit_code():
    assert visit_code_of([written("93000")]) is None
    assert visit_code_of([written("93000"), written("99309")]) == Code("99309", "CPT")


def test_the_modifiers_written_with_the_visit_code_are_kept():
    assert visit_code_of([written("99214", "25")]) == Code("99214", "CPT", ("25",))


def test_one_set_of_modifiers_written_once_and_left_off_once_is_kept():
    found = [written("99214", "25"), written("99214")]

    assert visit_code_of(found) == Code("99214", "CPT", ("25",))


def test_two_different_sets_of_modifiers_for_one_code_keep_none():
    found = [written("99214", "25"), written("99214", "95")]

    assert visit_code_of(found) == Code("99214", "CPT")


def test_visit_codes_keeps_only_the_e_m_codes_in_their_order():
    found = [written("93000"), written("99310"), written("36415"), written("99306")]

    assert [item.code for item in visit_codes(found)] == ["99310", "99306"]


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        (["25"], ("25",)),
        ([" 25 "], ("25",)),
        (["ai"], ("AI",)),
        (["59", "25"], ("25",)),
        (["XX", "26"], ()),
        ([], ()),
        (["24", "25", "57", "93", "95"], ("24", "25", "57", "93")),
    ],
)
def test_visit_modifiers_keeps_only_visit_modifiers_upper_cased_and_at_most_four(given, kept):
    assert visit_modifiers(given) == kept
