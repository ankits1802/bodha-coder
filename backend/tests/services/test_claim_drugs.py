import pytest

from app.services.claim_drugs import drugs_by_line, stored_drug

VIAL = {"ndc": "00003029305", "unit": "ML"}
LINES = {"J3301": 4, "J3301-JW": 2}


def test_a_drug_is_kept_by_its_code_and_modifiers_and_read_back_by_its_line():
    given = stored_drug("J3301", quantity="1", **VIAL)
    wasted = stored_drug("J3301-JW", quantity="0.5", **VIAL)

    assert wasted == {"code": "J3301", "modifiers": ["JW"], "quantity": "0.5", **VIAL}
    assert drugs_by_line([wasted, given], LINES) == {
        "J3301": {"code": "J3301", "quantity": "1", **VIAL},
        "J3301-JW": {"code": "J3301-JW", "quantity": "0.5", **VIAL},
    }
    assert drugs_by_line([given], LINES) == {"J3301": {"code": "J3301", "quantity": "1", **VIAL}}


@pytest.mark.parametrize(
    ("lines", "quantity", "shares"),
    [
        ({"J3301-JW": 2}, "1.5", {"J3301-JW": "1.5"}),
        (LINES, "1.5", {"J3301": "1", "J3301-JW": "0.5"}),
        ({"J3301": 1, "J3301-JW": 2}, "1", {"J3301": "0.333", "J3301-JW": "0.667"}),
        ({"J3301": 1, "J3301-JW": 1}, "20", {"J3301": "10", "J3301-JW": "10"}),
        (LINES, "0.001", {}),
        ({"J1100": 1}, "1", {}),
    ],
)
def test_a_drug_kept_by_its_code_alone_is_shared_by_the_units_of_that_code_s_lines(lines, quantity, shares):
    kept = {"code": "J3301", "quantity": quantity, **VIAL}
    found = drugs_by_line([kept], lines)
    assert {line: drug["quantity"] for line, drug in found.items()} == shares
    assert all((drug["code"], drug["ndc"]) == (line, VIAL["ndc"]) for line, drug in found.items())


def test_no_drug_is_read_from_a_claim_without_any():
    assert drugs_by_line(None, LINES) == {}
