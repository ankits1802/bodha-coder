from app.ai.file_fields import FileFieldsAnswer, FileText, located
from app.services.payer_matching import LISTED_PAYER, PayerRef, confident_payer, payer_of
from app.services.upload_matching import CHECK_BELOW, MODEL_ONLY, Matched

MEDICARE = PayerRef("p-medicare", "Medicare Part B", "medicare")
AETNA = PayerRef("p-aetna", "Aetna", "commercial")
PAYERS = [MEDICARE, AETNA]
PAGE = "Patient: Ada Quill   Insurance: Medicare Part B   Member ID on file"


def answered(payer: dict[str, str], page: str = PAGE) -> FileFieldsAnswer:
    return located(FileFieldsAnswer.model_validate({"payer": payer}), FileText("note.pdf", (page,)))


def test_a_listed_payer_the_page_names_is_applied():
    match = payer_of(answered({"id": "p-medicare", "quote": "Insurance: Medicare Part B"}), PAYERS)

    assert (match.value, match.confidence) == ("p-medicare", LISTED_PAYER)
    assert confident_payer(match) == "p-medicare"


def test_a_listed_payer_without_words_found_in_the_file_is_only_a_suggestion():
    match = payer_of(answered({"id": "p-aetna", "quote": "Primary insurance: Aetna Choice"}), PAYERS)

    assert (match.value, match.confidence) == ("p-aetna", MODEL_ONLY)
    assert confident_payer(match) is None


def test_a_payer_id_outside_the_practice_list_names_nobody():
    match = payer_of(answered({"id": "p-unknown", "quote": "Insurance: Medicare Part B"}), PAYERS)

    assert (match.value, match.confidence) == (None, 0.0)


def test_an_empty_payer_names_nobody():
    assert payer_of(answered({}), PAYERS) == Matched(None, 0.0)


def test_a_file_that_could_not_be_read_names_no_payer():
    assert payer_of(None, PAYERS) == Matched(None, 0.0)


def test_a_payer_is_only_looked_up_in_the_practice_list_given():
    assert payer_of(answered({"id": "p-medicare", "quote": "Insurance: Medicare Part B"}), []) == Matched(None, 0.0)


def test_only_a_match_at_or_above_the_threshold_is_applied():
    assert confident_payer(Matched("p-medicare", 0.9)) == "p-medicare"
    assert confident_payer(Matched("p-medicare", CHECK_BELOW)) == "p-medicare"
    assert confident_payer(Matched("p-medicare", 0.7)) is None
    assert confident_payer(Matched(None, 0.0)) is None
