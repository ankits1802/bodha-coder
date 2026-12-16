from __future__ import annotations

from app.ai.contracts import DiagnosisFinding, EmReview
from app.ai.evidence import stated_time, verified_diagnoses, verified_em
from app.ai.review import PROMPT_VERSION, review_note
from app.core.passages import StatedTime
from tests.ai.answers import as_text, patient_answer, review_inputs
from tests.fakes import FakeModelClient

NOTE = (
    "Nursing facility follow-up.\nAssessment and plan: 1. Hypertension, above goal on lisinopril 10 mg with systolic "
    "readings of 152 to 160: increase lisinopril to 20 mg daily. 2. Hyperlipidemia, stable.\n"
    "Total time on the date of service: 35 minutes."
)


def _em(**fields) -> EmReview:
    values = {
        "code": "99309",
        "problems": [
            {
                "name": "Hypertension",
                "category": "chronic_progressing",
                "assessment_quote": "Hypertension, above goal on lisinopril 10 mg",
                "plan_quote": "increase lisinopril to 20 mg daily",
            },
            {
                "name": "Hyperlipidemia",
                "category": "stable_chronic",
                "assessment_quote": "Hyperlipidemia, stable",
                "plan_quote": "continue atorvastatin 40 mg nightly",
            },
            {"name": "Gout", "category": "stable_chronic", "assessment_quote": "Gout, stable", "plan_quote": ""},
        ],
        "data": [{"kind": "test_result", "item": "BMP", "quote": "basic metabolic panel reviewed"}],
        "risk": [
            {
                "kind": "prescription_drug",
                "drug": "lisinopril",
                "decision": "increase",
                "effect_quote": "BP 150/90 at goal",
                "quote": "increase lisinopril to 20 mg daily",
            }
        ],
    }
    return EmReview.model_validate(values | fields)


def test_an_item_whose_quote_is_not_in_the_note_is_dropped_and_recorded():
    checked = verified_em(_em(), NOTE)
    assert [item.name for item in checked.problems] == ["Hypertension", "Hyperlipidemia"]
    assert checked.data == []
    assert [(item.drug, item.decision, item.effect_quote) for item in checked.risk] == [("lisinopril", "change", "")]
    assert [(item.element, item.item, item.field) for item in checked.unverified] == [
        ("problems", "Hyperlipidemia", "plan_quote"),
        ("problems", "Gout", "assessment_quote"),
        ("data", "BMP", "quote"),
        ("risk", "lisinopril", "effect_quote"),
    ]


def test_a_problem_whose_plan_is_not_in_the_note_stays_as_assessed_only():
    checked = verified_em(_em(), NOTE)
    assert checked.problems[1].plan_quote == ""
    assert checked.problems[0].plan_quote == "increase lisinopril to 20 mg daily"


def test_time_counts_only_when_its_statement_is_in_the_note_and_names_the_minutes():
    stated = verified_em(_em(time_minutes=35, time_quote="Total time on the date of service: 35 minutes."), NOTE)
    assert (stated.time_minutes, stated.unverified[-1].element) == (35, "risk")
    other = verified_em(_em(time_minutes=40, time_quote="Total time on the date of service: 35 minutes."), NOTE)
    assert (other.time_minutes, other.time_quote, other.unverified[-1].element) == (None, "", "time")
    absent = verified_em(_em(time_minutes=45, time_quote="I spent 45 minutes in total."), NOTE)
    assert absent.time_minutes is None


def test_time_stated_without_a_minutes_word_does_not_count():
    note = NOTE.replace("35 minutes.", "35.")

    checked = verified_em(_em(time_minutes=35, time_quote="Total time on the date of service: 35."), note)

    assert (checked.time_minutes, checked.time_quote, checked.unverified[-1].element) == (None, "", "time")


def test_a_stored_time_statement_is_read_back_only_with_its_minutes_and_its_quote():
    quote = "Total time on the date of service: 35 minutes."

    assert stated_time({"em": {"time_minutes": 35, "time_quote": quote}}) == StatedTime(quote, 35)
    assert stated_time({"em": {"time_minutes": 35, "time_quote": ""}}) is None
    assert stated_time({"em": {"time_minutes": None, "time_quote": quote}}) is None
    assert stated_time({"em": None}) is None
    assert stated_time(None) is None


def test_a_diagnosis_keeps_as_found_only_the_evidence_quotes_the_note_holds():
    held = "Hypertension, above goal on lisinopril 10 mg"
    diagnosis = DiagnosisFinding(
        name="Hypertension", icd10="I10", status="supported", evidence=[held, "I50.22 is supported for review"]
    )

    [checked] = verified_diagnoses([diagnosis], NOTE)
    [unheld] = verified_diagnoses([diagnosis.model_copy(update={"evidence": ["Chronic systolic heart failure"]})], NOTE)

    assert (checked.found, unheld.found) == ([held], [])
    assert verified_diagnoses([diagnosis], None)[0].found == []


def test_without_note_text_nothing_is_verified():
    checked = verified_em(_em(), None)
    assert (checked.problems, checked.data, checked.risk) == ([], [], [])
    assert [item.field for item in checked.unverified] == ["assessment_quote"] * 3 + ["quote", "quote"]


async def test_review_note_stores_only_verified_evidence_with_the_new_prompt_version():
    em = _em().model_dump(exclude={"unverified"})
    client = FakeModelClient([as_text({"patient": patient_answer(), "em": em})])
    outcome = await review_note(client, review_inputs(sections=("em",), note_text=NOTE))
    assert outcome.prompt_version == PROMPT_VERSION == "2026.12.7"
    assert outcome.report.em is not None
    assert [item.name for item in outcome.report.em.problems] == ["Hypertension", "Hyperlipidemia"]
    assert len(outcome.report.em.unverified) == 4
