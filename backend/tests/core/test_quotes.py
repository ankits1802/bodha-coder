import pytest

from app.core.quotes import NoteQuotes, folded_text

NOTE = (
    "Assessment and plan:\n1. Hypertension, above goal on amlodipine 5 mg: increase amlo-\ndipine to 10 mg daily.\n"
    "2. Type 2 diabetes, A1c 7.2%, at goal: continue metformin 500 mg twice daily."
)


def test_folding_keeps_letters_and_digits_and_turns_the_rest_into_single_spaces():
    assert folded_text("  BP 148/92,\n\tHR  76. ") == "bp 148 92 hr 76"
    assert folded_text("metfor-\nmin") == "metformin"


@pytest.mark.parametrize(
    "quote",
    [
        "hypertension above goal on amlodipine 5 mg",
        "HYPERTENSION, ABOVE GOAL",
        "increase amlodipine to 10 mg daily",
        "A1c 7.2% at goal",
        "Type 2 diabetes A1c 7 2",
        "continue metformin 500 mg twi",
    ],
)
def test_a_quote_is_found_across_case_punctuation_line_breaks_a_hyphenated_line_end_and_a_cut_last_word(quote):
    assert NoteQuotes(NOTE).contains(quote) is True


@pytest.mark.parametrize(
    "quote",
    [
        "increase metformin",
        "Hypertension at goal",
        "A1c 72",
        "tension",
        "",
        "  ",
        "BP",
    ],
)
def test_a_quote_not_in_the_note_a_part_word_or_a_quote_too_short_is_not_found(quote):
    assert NoteQuotes(NOTE).contains(quote) is False


def test_an_empty_note_contains_nothing():
    assert NoteQuotes("").contains("increase amlodipine") is False
