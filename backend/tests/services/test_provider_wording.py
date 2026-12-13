import pytest

from app.core.errors import Invalid
from app.services.addenda import provider_wording, question_payload
from app.services.finding import Finding
from app.services.written_questions import NO_CODES, NO_LABELS

DIAGNOSIS = Finding(
    "diagnosis",
    "dx:E11.65",
    "ask",
    "Type 2 diabetes with hyperglycemia (E11.65)",
    "",
    detail={"options": ["Yes, E11.65", "No", "Clinically undetermined"]},
)
QUERY = Finding(
    "cdi_query",
    "cdiq-1",
    "ask",
    "Please clarify the stage of the kidney disease.",
    "",
    detail={"options": ["Stage 3a", "Stage 3b", "Bill as N18.30"]},
)


def test_a_topic_or_an_option_the_coder_cannot_edit_is_cleaned_never_sent_with_a_code():
    payload = question_payload(DIAGNOSIS, "Please document whether the diabetes is controlled.")
    assert payload["topic"] == "Whether the diabetes is controlled"
    assert payload["options"] == ["No", "Clinically undetermined", "Other"]
    query = question_payload(QUERY, "")
    assert (query["text"], query["topic"]) == (
        "Please clarify the stage of the kidney disease.",
        "The stage of the kidney disease",
    )
    assert query["options"] == ["Stage 3a", "Stage 3b", "Other"]


def test_bodhas_own_wording_is_screened_too_so_the_coder_edits_it_before_sending():
    with pytest.raises(Invalid) as refused:
        question_payload(DIAGNOSIS, "")
    assert refused.value.message == NO_CODES
    worded = Finding("cdi_query", "cdiq-2", "ask", "Would the coders accept stage 3a?", "")
    with pytest.raises(Invalid) as labelled:
        question_payload(worded, "")
    assert labelled.value.message == NO_LABELS


def test_a_request_asked_again_drops_the_earlier_visit_level_topic():
    earlier = {"key": "level_support", "text": "Is there anything the note does not yet say?", "topic": "Visit level"}
    again = provider_wording({**earlier, "section": None, "context": [], "options": []})
    assert again["topic"] == "Is there anything the note does not yet say"
    assert (again["key"], again["text"], again["options"]) == ("level_support", earlier["text"], [])
