from datetime import date

import pytest

from app.services.addendum_text import Answer, addendum_body, late_entry_header, signed_text, statement, topic_of
from app.services.query_options import NOT_AGREED, NOT_APPLICABLE, offered_options

CKD = {"key": "dx:N18.30", "text": "Stage not documented", "topic": "CKD, stable"}
DIABETES = {
    "key": "q-1",
    "text": (
        "Diabetes mellitus is documented and the patient takes metformin. Please clarify the type of diabetes mellitus."
    ),
}


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        (DIABETES["text"], "The type of diabetes mellitus"),
        ("What stage is the kidney disease?", "What stage is the kidney disease"),
        ("Could you specify the acuity of the heart failure?", "The acuity of the heart failure"),
        ("  please   document the CKD stage.  ", "The CKD stage"),
    ],
)
def test_the_topic_is_the_question_without_its_lead_in_or_closing_mark(text, topic):
    assert topic_of(text) == topic


def test_a_long_topic_is_cut_at_a_word_within_eighty_characters():
    topic = topic_of("Please clarify " + "the very long clinical indicator " * 5)
    assert len(topic) <= 80 and not topic.endswith(" ") and topic.startswith("The very long clinical indicator")


def test_an_answer_reads_as_a_statement_with_one_full_stop():
    assert statement(CKD, Answer("dx:N18.30", "Yes", None)) == "CKD, stable: Yes."
    assert statement(CKD, Answer("dx:N18.30", "Yes", "Stage 3a, eGFR 38.")) == "CKD, stable: Yes. Stage 3a, eGFR 38."
    assert statement(CKD, Answer("dx:N18.30", "Other", "stage 3b  ")) == "CKD, stable: stage 3b."
    assert statement(CKD, Answer("dx:N18.30", "Other", "Is it 3b?")) == "CKD, stable: Is it 3b?"
    assert statement(CKD, Answer("dx:N18.30", "", None)) is None
    assert statement(DIABETES, Answer("q-1", "Type 2 diabetes mellitus", None)) == (
        "The type of diabetes mellitus: Type 2 diabetes mellitus."
    )


def test_the_addendum_is_a_late_entry_built_only_from_the_answers_in_question_order():
    answers = [Answer("q-1", "Type 2 diabetes mellitus", None), Answer("dx:N18.30", "Other", "Stage 3a")]
    header = late_entry_header("Elena Varga, MD", signed_on=date(2026, 12, 4), visit_on=date(2026, 11, 25))
    text = signed_text(header, addendum_body([CKD, DIABETES], answers))
    assert text == (
        "Late entry by Elena Varga, MD on 4 Dec 2026 for the visit of 25 Nov 2026:\n"
        "CKD, stable: Stage 3a.\n"
        "The type of diabetes mellitus: Type 2 diabetes mellitus."
    )


def test_a_suspected_diagnosis_is_never_offered_as_yes_or_no():
    assert offered_options({"status": "suspected"}) == ["Confirmed", "Ruled out", "Clinically undetermined", "Other"]
    assert offered_options({"status": "needs_specificity"}) == ["Yes", "No", "Clinically undetermined", "Other"]
    assert offered_options({"status": "suspected", "options": ["Acute", "Chronic", "Other"]}) == [
        "Acute",
        "Chronic",
        "Clinically undetermined",
        "Other",
    ]
    assert offered_options({"options": ["Type 1", "Type 2", "Other", "Clinically undetermined"]}) == [
        "Type 1",
        "Type 2",
        "Clinically undetermined",
        "Other",
    ]


def test_ruling_out_and_doesnt_apply_count_as_not_agreeing_like_no():
    assert {"No", "Ruled out", "Clinically undetermined", "Other", NOT_APPLICABLE} == set(NOT_AGREED)


def test_doesnt_apply_adds_no_line_even_with_a_reason_and_counts_as_not_agreed():
    written = {"key": "written:abc", "text": "Please document the HPI if it applies.", "topic": "HPI"}
    answers = [Answer("dx:N18.30", "Yes", None), Answer("written:abc", "Doesn't apply", "Not seen for this today")]

    assert statement(written, answers[1]) is None
    assert addendum_body([CKD, written], answers) == "CKD, stable: Yes."
    assert "Doesn't apply" in NOT_AGREED
