import pytest

from app.core.errors import Invalid
from app.services.query_metrics import scored_choices
from app.services.written_questions import WrittenInput, is_written_key, written_question, written_questions


def test_a_written_question_is_trimmed_and_keyed_by_its_wording_whatever_the_case():
    first = written_question("  Please   document the CKD stage. ")
    second = written_question("please document the ckd stage.")
    assert first.text == "Please document the CKD stage."
    assert first.key == second.key
    assert is_written_key(first.key)
    assert first.key != written_question("Please document the CKD cause.").key
    assert not is_written_key("dx:N18.30")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ok",
        "Would this lower the reimbursement?",
        "Is $25 the copay?",
        "Do the fees change?",
        "Is 99214 supported?",
        "Does the note support 36415?",
        "Was 1123F documented?",
        "Is J1100 on the order?",
        "Does the note support E11.65?",
        "Is N1830 more accurate?",
        "Is I10 still current?",
        "x" * 1001,
    ],
)
def test_a_written_question_is_refused_when_empty_too_long_or_about_payment_or_visit_codes(text):
    with pytest.raises(Invalid):
        written_question(text)


def test_a_lab_value_or_a_vitamin_name_is_not_mistaken_for_a_code():
    assert written_question("Was the B12 of 180 or the WBC of 12.5 treated?").text.startswith("Was the B12")
    assert written_question("Was the A1c 8.4 or the eGFR 38 addressed at T12?").text.endswith("T12?")


def test_answers_to_written_questions_stay_out_of_the_agreement_rate():
    written = written_question("Please document the CKD stage.").key
    answers = [{"key": "dx:N18.30", "choice": "Yes"}, {"key": written, "choice": "Other", "comment": "Stage 3a"}]
    assert scored_choices(answers) == ("Yes",)


def test_a_written_question_takes_its_topic_and_an_optional_quote_from_the_note():
    note_text = "\n".join(["A1c 8.4.", "eGFR 38."])
    asked = [WrittenInput("Please document the CKD stage.", "eGFR  38")]
    [question] = written_questions(asked, open_option="Other", note_text=note_text)
    assert (question["topic"], question["context"], question["options"]) == ("The CKD stage", ["eGFR 38"], ["Other"])
    invented = [WrittenInput("Please document the CKD stage.", "eGFR 52")]
    with pytest.raises(Invalid):
        written_questions(invented, open_option="Other", note_text=note_text)
