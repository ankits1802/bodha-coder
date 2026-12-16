from decimal import Decimal

import pytest

from app.services.rule_check_requests import ShownEstimate, check_tokens, costs_more_than_shown

SHOWN = ShownEstimate(notes=2, cents=30, rule_ids=("rule-1",))
UNPRICED = ShownEstimate(notes=2, cents=None, rule_ids=("rule-1",))


@pytest.mark.parametrize(
    ("notes", "cents", "shown", "refused"),
    [
        (2, 30, SHOWN, False),
        (1, 15, SHOWN, False),
        (2, 29, SHOWN, False),
        (3, 30, SHOWN, True),
        (2, 31, SHOWN, True),
        (2, None, SHOWN, True),
        (2, 30, UNPRICED, True),
        (2, None, UNPRICED, False),
        (0, 0, SHOWN, False),
        (0, None, UNPRICED, False),
    ],
)
def test_a_start_is_refused_only_for_more_notes_a_higher_cost_or_a_cost_the_person_did_not_see(
    notes, cents, shown, refused
):
    assert costs_more_than_shown(notes, cents, shown) is refused


def test_before_any_check_on_the_model_the_answer_counts_every_question_and_the_thinking_budget():
    assert check_tokens(8_000, 3, None, 8_192) == (2_000, 3 * 80 + 8_192)


def test_after_checks_on_the_model_the_answer_follows_their_tokens_per_question():
    assert check_tokens(8_000, 4, Decimal(300), 8_192) == (2_000, 1_200)
