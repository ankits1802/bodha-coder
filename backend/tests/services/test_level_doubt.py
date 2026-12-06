import random

from app.ai.contracts import UnverifiedQuote
from app.codes.billing_codes import Code
from app.services.level_doubt import (
    ANSWERS_DIFFER,
    FEWEST_ELEMENTS,
    QUOTES_DROPPED,
    doubt_cap,
    doubt_signs,
    least_certain,
)
from app.services.visit_level import em_finding
from tests.em_reports import em_at

DROPPED = {"element": "risk", "item": "amlodipine", "field": "quote", "quote": "start amlodipine"}


def _elements(problems: str | None, data: str, risk: str) -> dict:
    return {
        "problems": {"level": problems, "reason": ""},
        "data": {"level": data, "reason": ""},
        "risk": {"level": risk, "reason": ""},
    }


def _detail(**fields) -> dict:
    agreeing = {
        "rail": None,
        "model_code": "99214",
        "mdm_level": "Moderate",
        "mdm_elements": _elements("Moderate", "Moderate", "Moderate"),
        "time_minutes": None,
        "unverified": [],
    }
    return agreeing | fields


def test_a_reading_whose_answers_agree_on_every_element_with_no_dropped_quote_shows_no_doubt():
    assert doubt_signs(_detail(), "99214") == ()


def test_the_answers_differ_when_the_evidence_or_the_billed_code_review_lowered_the_models_code():
    assert doubt_signs(_detail(rail="mdm", model_code="99215"), "99214") == (ANSWERS_DIFFER,)
    assert doubt_signs(_detail(rail="code_review"), "99213") == (ANSWERS_DIFFER,)


def test_the_answers_differ_when_the_verified_evidence_reaches_above_the_models_code():
    high = _detail(mdm_level="High", mdm_elements=_elements("High", "Moderate", "High"))
    assert doubt_signs(high, "99214") == (ANSWERS_DIFFER,)
    assert doubt_signs(_detail(time_minutes=45), "99214") == (ANSWERS_DIFFER,)


def test_a_quote_the_note_does_not_hold_is_a_sign_of_doubt():
    assert doubt_signs(_detail(unverified=[DROPPED]), "99214") == (QUOTES_DROPPED,)


def test_a_level_on_exactly_two_elements_is_a_sign_of_doubt_unless_the_total_time_reaches_it():
    thin = _detail(mdm_elements=_elements("Moderate", "Straightforward", "Moderate"))
    assert doubt_signs(thin, "99214") == (FEWEST_ELEMENTS,)
    assert doubt_signs(thin | {"time_minutes": 30}, "99214") == ()
    assert doubt_signs(thin | {"time_minutes": 29}, "99214") == (FEWEST_ELEMENTS,)


def test_the_element_count_is_read_at_the_level_bodha_found_not_the_billed_one():
    raised = _detail(model_code="99215", mdm_level="High", mdm_elements=_elements("High", "Moderate", "High"))
    assert doubt_signs(raised, "99215") == (FEWEST_ELEMENTS,)
    assert doubt_signs(raised, "99214") == ()


def test_a_level_without_decision_making_has_no_element_count_to_be_thin():
    assert doubt_signs(_detail(mdm_elements=None), "99214") == ()
    assert doubt_signs(_detail(mdm_elements=_elements(None, "Straightforward", "Low")), "99211") == ()


def test_every_sign_is_counted_once_in_a_fixed_order():
    thin = _elements("Moderate", "Low", "Moderate")
    detail = _detail(rail="code_review", unverified=[DROPPED], mdm_elements=thin)
    assert doubt_signs(detail, "99214") == (ANSWERS_DIFFER, QUOTES_DROPPED, FEWEST_ELEMENTS)


def test_the_visit_level_finding_carries_what_the_signs_read():
    em = em_at("99214", "Moderate")
    billed = (Code("99214", "CPT"), Code("I10", "ICD-10"))
    kept = em_finding(em, billed)
    dropped = em_finding(em.model_copy(update={"unverified": [UnverifiedQuote(**DROPPED)]}), billed)

    assert (kept.action, kept.code_after) == ("keep", "99214")
    assert doubt_signs(kept.detail, kept.code_after) == (FEWEST_ELEMENTS,)
    assert doubt_signs(dropped.detail, dropped.code_after) == (QUOTES_DROPPED, FEWEST_ELEMENTS)


def test_the_picks_are_a_fifth_of_the_random_sample_rounded_up_and_never_more_than_five():
    assert [doubt_cap(size) for size in (0, 1, 5, 6, 10, 11, 25, 200)] == [0, 1, 1, 2, 2, 3, 5, 5]


def test_the_least_certain_notes_come_first_and_notes_without_doubt_are_never_picked():
    doubts = {"a": 0, "b": 3, "c": 1, "d": 2}
    assert least_certain(doubts, 2, random.Random(1)) == ["b", "d"]
    assert least_certain(doubts, 10, random.Random(1)) == ["b", "d", "c"]
    assert least_certain(doubts, 0, random.Random(1)) == []
    assert least_certain({"a": 0}, 3, random.Random(1)) == []


def test_equal_doubt_is_settled_by_the_rounds_seed():
    doubts = {"a": 1, "b": 1, "c": 1, "d": 2}
    chosen = least_certain(doubts, 2, random.Random(5))
    assert chosen[0] == "d" and chosen[1] in {"a", "b", "c"}
    assert chosen == least_certain(doubts, 2, random.Random(5))
