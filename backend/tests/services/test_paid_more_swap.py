from datetime import date

from app.codes.fees import pays_more
from app.services.finding import Finding
from app.services.findings import held_if_paid_more

SERVICE_DATE = date(2026, 11, 20)


def _swap(before: str, after: str) -> Finding:
    return Finding("em", "em", "replace", "Nursing facility, initial", "", before, after, (), None, {}, "accept")


def test_a_swap_to_a_code_that_pays_more_waits_for_the_coder_to_choose_it():
    held = held_if_paid_more(_swap("99308", "99306"), SERVICE_DATE)

    assert held.default_choice == "keep"
    assert held.detail["pays_more"] is True


def test_a_swap_to_a_code_that_pays_less_keeps_bodha_s_suggestion():
    assert held_if_paid_more(_swap("99306", "99308"), SERVICE_DATE).default_choice == "accept"
    lowered = Finding("em", "em", "lower", "", "", "99310", "99309", (), None, {}, "accept")
    assert held_if_paid_more(lowered, SERVICE_DATE) is lowered


def test_pays_more_compares_the_medicare_amounts_of_two_codes():
    assert pays_more("99306", "99308", service_date=SERVICE_DATE) is True
    assert pays_more("99308", "99306", service_date=SERVICE_DATE) is False
    assert pays_more("99306", "00000", service_date=SERVICE_DATE) is False


def test_the_amounts_are_those_of_the_place_the_visit_was_seen_in():
    assert pays_more("99309", "99214", service_date=SERVICE_DATE, place_code="31") is True
    assert pays_more("99309", "99214", service_date=SERVICE_DATE, place_code="32") is False
    assert pays_more("99309", "99214", service_date=SERVICE_DATE) is False


def test_a_swap_in_a_facility_waits_for_the_coder_when_the_facility_amount_is_higher():
    skilled = held_if_paid_more(_swap("99214", "99309"), SERVICE_DATE, "31")
    assert (skilled.default_choice, skilled.detail["pays_more"]) == ("keep", True)
    assert held_if_paid_more(_swap("99214", "99309"), SERVICE_DATE, "32").default_choice == "accept"
