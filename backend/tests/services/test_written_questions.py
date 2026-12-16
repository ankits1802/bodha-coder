import pytest

from app.core.errors import Invalid
from app.services.query_metrics import scored_choices
from app.services.written_questions import (
    MAX_WRITTEN,
    NO_CODES,
    NO_LABELS,
    WrittenInput,
    is_written_key,
    leading_reason,
    plain_for_provider,
    refuse_label_wording,
    sendable,
    written_question,
    written_questions,
)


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


def test_sendable_wording_is_exactly_what_a_written_question_accepts():
    assert sendable("Please document the stage of the kidney disease.")
    assert not sendable("ok")
    assert not sendable("Is the E11.9 still right?")
    assert not sendable("Would this raise the payment?")
    assert leading_reason("Is 99214 right?") == NO_CODES
    assert leading_reason("Document the plan.") is None


def test_a_question_naming_a_u_category_diagnosis_code_is_refused_but_insulin_strengths_are_not():
    assert leading_reason("Does U07.1 still apply after the negative test?") == NO_CODES
    assert leading_reason("Is U099 the right condition?") == NO_CODES
    assert not sendable("Please confirm U09.9 for the long COVID symptoms.")
    assert leading_reason("Is she still taking U500 insulin before meals?") is None


def test_wording_for_the_provider_also_leaves_out_levels_billing_and_audit_words_but_not_clinical_ones():
    assert plain_for_provider("A prescribed medication is not addressed in the plan")
    assert plain_for_provider("Please document the A1c level today.")
    assert not plain_for_provider("Documentation does not support a high-level visit")
    assert not plain_for_provider("The E/M level is not supported")
    assert not plain_for_provider("Upcoding pattern in the plan")
    assert not plain_for_provider("Please confirm before we bill the visit.")


def test_ten_questions_of_ones_own_may_go_and_an_eleventh_is_refused():
    asked = [WrittenInput(f"Please document finding number {index}.") for index in range(MAX_WRITTEN)]

    assert MAX_WRITTEN == 10
    assert len(written_questions(asked, open_option="Other", note_text="")) == 10
    with pytest.raises(Invalid):
        written_questions([*asked, WrittenInput("One question too many here.")], open_option="Other", note_text="")


@pytest.mark.parametrize(
    "text",
    [
        "Please document more so we can rebill this visit.",
        "Was this unbillable?",
        "Could the coder confirm the stage?",
        "Please document the complexity of your decisions.",
        "Is this a level 4 visit?",
        "Is this a level-IV visit?",
        "Is this level v?",
        "Please document the E&M work.",
        "Please document the E & M work.",
        "Would CMS accept this?",
        "Will this lead to a denial?",
        "Would the insurer accept this?",
        "Is this an overpayment?",
        "Should a modifier be added?",
    ],
)
def test_a_question_naming_billing_coders_complexity_levels_or_payers_is_refused_when_sent(text):
    with pytest.raises(Invalid) as refused:
        refuse_label_wording(text)
    assert refused.value.message == NO_LABELS
    assert not plain_for_provider(text)
    with pytest.raises(Invalid):
        written_question(text)


@pytest.mark.parametrize(
    "text",
    [
        "Please document the stage of the kidney disease.",
        "Please document the A1c level today.",
        "Was the full code status discussed?",
        "Was the patient a full code?",
        "Was the potassium level 4.2 rechecked?",
    ],
)
def test_clinical_wording_still_goes_to_the_provider(text):
    refuse_label_wording(text)
    assert plain_for_provider(text)
