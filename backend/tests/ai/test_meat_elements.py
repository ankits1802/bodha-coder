from __future__ import annotations

from typing import Any

from app.ai.bundle import bundle_schema
from app.ai.contracts import DiagnosisFinding, MeatElements
from app.ai.evidence import meat_states, verified_diagnoses
from app.ai.prompts.diagnoses import DIAGNOSES_TASK
from app.ai.review import PROMPT_VERSION, review_note
from tests.ai.answers import as_text, patient_answer, review_inputs
from tests.fakes import FakeModelClient

NOTE = (
    "Follow-up of blood pressure. Home readings 150s over 90s. BP 152/94 today.\n"
    "Assessment and plan: Hypertension, above goal on lisinopril 10 mg. Increase lisinopril to 20 mg daily. "
    "Recheck in 4 weeks."
)
HYPERTENSION_ELEMENTS = {
    "monitor": {"present": True, "quote": "Home readings 150s over 90s"},
    "evaluate": {"present": True, "quote": "BP 152/94 today"},
    "assess": {"present": True, "quote": "Hypertension, above goal on lisinopril 10 mg"},
    "treat": {"present": True, "quote": "Increase lisinopril to 40 mg daily"},
}


def _diagnosis(elements: dict[str, Any] | None, **fields: Any) -> DiagnosisFinding:
    values = {"name": "Hypertension", "icd10": "I10", "status": "supported", "meat": "Assessed and treated."}
    if elements is not None:
        values["meat_elements"] = elements
    return DiagnosisFinding.model_validate(values | fields)


def _states(diagnosis: DiagnosisFinding) -> dict[str, tuple[str | None, str]]:
    assert diagnosis.meat_elements is not None
    return {name: (item.state, item.quote) for name, item in diagnosis.meat_elements.by_name().items()}


def test_a_reading_stored_before_the_elements_still_reads_and_has_none():
    stored = {"name": "Hypertension", "icd10": "I10", "status": "supported", "meat": "Assessed.", "evidence": ["BP"]}
    diagnosis = DiagnosisFinding.model_validate(stored)
    assert diagnosis.meat_elements is None
    assert verified_diagnoses([diagnosis], NOTE) == [diagnosis.model_copy(update={"found": []})]


def test_an_element_is_met_only_when_its_quote_is_found_in_the_note():
    [checked] = verified_diagnoses([_diagnosis(HYPERTENSION_ELEMENTS)], NOTE)
    assert _states(checked) == {
        "monitor": ("met", "Home readings 150s over 90s"),
        "evaluate": ("met", "BP 152/94 today"),
        "assess": ("met", "Hypertension, above goal on lisinopril 10 mg"),
        "treat": ("not_found", "Increase lisinopril to 40 mg daily"),
    }


def test_an_element_not_claimed_is_no_and_loses_any_quote_and_one_claimed_without_a_quote_is_not_found():
    elements = {"monitor": {"present": False, "quote": "BP 152/94 today"}, "treat": {"present": True, "quote": ""}}
    [checked] = verified_diagnoses([_diagnosis(elements)], NOTE)
    assert _states(checked) == {
        "monitor": ("no", ""),
        "evaluate": ("no", ""),
        "assess": ("no", ""),
        "treat": ("not_found", ""),
    }


def test_without_note_text_no_element_is_met():
    [checked] = verified_diagnoses([_diagnosis(HYPERTENSION_ELEMENTS)], None)
    assert {state for state, _ in _states(checked).values()} == {"not_found"}


def test_the_elements_never_change_the_status_or_the_summary():
    [checked] = verified_diagnoses([_diagnosis(HYPERTENSION_ELEMENTS, status="needs_specificity")], "")
    assert (checked.status, checked.meat) == ("needs_specificity", "Assessed and treated.")


def test_stored_states_name_each_element_and_an_unchecked_claim_is_not_trusted():
    unchecked = MeatElements.model_validate({"assess": {"present": True, "quote": "Hypertension, above goal"}})
    assert meat_states(unchecked) == {
        "monitor": {"state": "no", "quote": ""},
        "evaluate": {"state": "no", "quote": ""},
        "assess": {"state": "not_found", "quote": "Hypertension, above goal"},
        "treat": {"state": "no", "quote": ""},
    }


def test_the_schema_asks_for_each_element_with_a_flag_and_a_quote_and_never_for_the_state():
    schema = bundle_schema(["diagnoses"])
    finding = schema["$defs"]["DiagnosisFinding"]["properties"]
    assert list(finding)[:4] == ["name", "icd10", "meat_elements", "status"]
    assert finding["meat_elements"]["$ref"] == "#/$defs/MeatElements"
    assert list(schema["$defs"]["MeatElements"]["properties"]) == ["monitor", "evaluate", "assess", "treat"]
    assert list(schema["$defs"]["MeatElement"]["properties"]) == ["present", "quote"]


def test_the_prompt_defines_each_element_and_ties_the_status_to_them():
    text = " ".join(DIAGNOSES_TASK.split())
    assert "- monitor: signs, symptoms, disease progression or disease regression of this condition" in text
    assert "- evaluate: test results, examination findings or the response to treatment for this condition" in text
    assert "- assess: the condition assessed at this encounter: its status with tests ordered, a discussion" in text
    assert "- treat: a medication, therapy, referral or other treatment modality for this condition" in text
    assert "the past medical history or the problem list alone counts for none of them" in text
    assert '"supported": the note documents the condition with assess AND at least one of monitor' in text
    assert "quote is ONE verbatim quote from this encounter that shows it" in text


async def test_review_note_checks_the_elements_against_the_note_it_read_under_the_new_prompt_version():
    answer = _diagnosis(HYPERTENSION_ELEMENTS).model_dump(mode="json", exclude={"meat_elements"})
    answer["meat_elements"] = HYPERTENSION_ELEMENTS
    client = FakeModelClient([as_text({"patient": patient_answer(), "diagnoses": [answer]})])

    outcome = await review_note(client, review_inputs(sections=("diagnoses",), note_text=NOTE))

    assert outcome.prompt_version == PROMPT_VERSION == "2026.12.7"
    assert "MEAT elements, judged for each condition at THIS encounter only." in client.calls[0].prompt
    [diagnosis] = outcome.report.diagnoses or []
    assert _states(diagnosis)["treat"] == ("not_found", "Increase lisinopril to 40 mg daily")
    assert _states(diagnosis)["assess"][0] == "met"
