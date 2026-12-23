import pytest

from app.codes.billing_codes import Code
from app.codes.claim_fields import claim_needs, clia_number, ndc_digits

VISIT = Code("99309", "CPT", [])
DIABETES = Code("E11.9", "ICD-10", [])


@pytest.mark.parametrize(
    ("place", "facility", "admission"),
    [("11", False, False), ("12", False, False), ("10", False, False), ("32", True, False), ("31", True, False)]
    + [("21", True, True), ("51", True, True), ("22", True, False), ("23", True, False)],
)
def test_the_place_decides_whether_a_facility_and_an_admission_date_are_needed(place, facility, admission):
    needs = claim_needs(place, [VISIT, DIABETES])
    assert (needs.facility, needs.admission) == (facility, admission)


def test_a_waived_test_needs_the_clia_number_and_another_lab_code_only_shows_it():
    assert claim_needs("11", [VISIT]).lab is False
    lab = claim_needs("11", [VISIT, Code("80053", "CPT", [])])
    assert (lab.lab, lab.clia) == (True, False)
    waived = claim_needs("11", [Code("83036", "CPT", ["QW"])])
    assert (waived.lab, waived.clia) == (True, True)


def test_each_drug_line_is_named_once_by_its_code_and_modifiers_with_all_its_units():
    codes = [Code("J3301", "CPT", (), 4), VISIT, Code("J1100", "CPT"), Code("J3301", "CPT", ("RT", "JW"), 2)]
    assert list(claim_needs("11", codes).drugs.items()) == [("J3301", 4), ("J1100", 1), ("J3301-JW-RT", 2)]


@pytest.mark.parametrize(
    ("text", "digits"),
    [
        ("00641036725", "00641036725"),
        ("0641-0367-25", "00641036725"),
        ("50242-040-62", "50242004062"),
        ("60575-4112-1", "60575411201"),
        ("50242-0040-62", "50242004062"),
        ("0641036725", None),
        ("641-367-25", None),
        ("0641-0367", None),
        ("0641-O367-25", None),
        ("", None),
    ],
)
def test_an_ndc_becomes_eleven_digits_or_is_refused(text, digits):
    assert ndc_digits(text) == digits


@pytest.mark.parametrize(
    ("text", "number"), [("05d1234567", "05D1234567"), ("05 D 1234567", "05D1234567"), ("051234567", None), ("", None)]
)
def test_a_clia_number_has_two_digits_a_d_and_seven_digits(text, number):
    assert clia_number(text) == number
