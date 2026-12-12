import pytest

from app.ai.contracts import DataEvidence, EmReview, ProblemEvidence, RiskEvidence
from app.codes.mdm import RISK_KIND_LABELS, RISK_KINDS
from app.services.drug_names import is_named_drug
from app.services.em_evidence import count_evidence, effect_assessed, is_total_time


def _problem(name: str, category: str, plan: str = "") -> ProblemEvidence:
    return ProblemEvidence(name=name, category=category, assessment_quote=name, plan_quote=plan)


def _drug(drug: str, decision: str, quote: str, effect: str = "") -> RiskEvidence:
    return RiskEvidence(kind="prescription_drug", drug=drug, decision=decision, quote=quote, effect_quote=effect)


def _why(em: EmReview, element: str) -> list[tuple[str, bool, str]]:
    return [(item.label, item.counted, item.why) for item in count_evidence(em).items if item.element == element]


def test_a_bare_continue_order_is_low_risk_and_its_effect_assessed_is_moderate():
    bare = EmReview(code="99309", risk=[_drug("metoprolol", "continue", "Continue metoprolol 25 mg twice daily")])
    assert count_evidence(bare).risk == "Low"
    assert _why(bare, "risk") == [("metoprolol", True, "no_effect_assessed")]
    assessed = EmReview(
        code="99309", risk=[_drug("lisinopril", "continue", "Continue lisinopril 10 mg daily", "BP 128/76, at goal")]
    )
    assert count_evidence(assessed).risk == "Moderate"


@pytest.mark.parametrize(
    ("drug", "quote", "why"),
    [
        ("current medications", "Continue current medications.", "no_drug_named"),
        ("meds", "Continue meds.", "no_drug_named"),
        ("lisinopril", "Continue current medications.", "no_drug_named"),
    ],
)
def test_a_drug_the_quote_does_not_name_is_not_drug_management(drug, quote, why):
    em = EmReview(code="99309", risk=[_drug(drug, "continue", quote, "BP 128/76")])
    assert (count_evidence(em).risk, _why(em, "risk")[0][1:]) == ("Straightforward", (False, why))


@pytest.mark.parametrize(
    ("effect", "drug", "assessed"),
    [
        ("BP 128/76, at goal", "lisinopril", True),
        ("A1c 6.9%", "metformin", True),
        ("tolerating it without stomach upset", "metformin", True),
        ("heart rate 104", "metoprolol", True),
        ("Continue metoprolol 25 mg twice daily", "metoprolol", False),
        ("Type 2 diabetes", "metformin", False),
        ("blood pressure", "amlodipine", False),
    ],
)
def test_an_effect_is_a_response_or_a_measured_value_not_the_dose(effect, drug, assessed):
    assert effect_assessed(effect, drug) is assessed


def test_two_problems_only_listed_without_plans_count_as_one_low_problem():
    em = EmReview(
        code="99309", problems=[_problem("Hypertension", "stable_chronic"), _problem("Diabetes", "stable_chronic")]
    )
    assert count_evidence(em).problems == "Low"
    assert [why for _, _, why in _why(em, "problems")] == ["no_plan", "no_plan"]
    planned = EmReview(
        code="99309",
        problems=[
            _problem("Hypothyroidism", "stable_chronic", "continue levothyroxine 75 mcg daily"),
            _problem("Hyperlipidemia", "stable_chronic", "continue atorvastatin 40 mg nightly"),
        ],
    )
    assert count_evidence(planned).problems == "Moderate"


@pytest.mark.parametrize("plan", ["Continue current medications.", "Follow up next month.", "Hypertension, stable."])
def test_a_plan_that_names_nothing_specific_is_not_a_plan_of_its_own(plan):
    em = EmReview(code="99309", problems=[_problem("Hypertension", "chronic_progressing", plan)])
    assert (count_evidence(em).problems, _why(em, "problems")[0][2]) == ("Low", "generic_plan")


def test_nursing_notes_and_the_mar_are_not_external_notes():
    data = [
        DataEvidence(kind="external_note", item="nursing notes", source="facility nursing", quote="Nursing notes"),
        DataEvidence(kind="external_note", item="MAR", source="medication administration record", quote="MAR"),
        DataEvidence(kind="external_note", item="discharge summary", source="Mercy Hospital", quote="Summary"),
    ]
    em = EmReview(code="99309", data=data)
    assert [why for _, _, why in _why(em, "data")] == ["internal_record", "internal_record", ""]
    assert count_evidence(em).data == "Straightforward"


def test_a_test_ordered_and_reviewed_counts_once_and_two_unique_tests_are_limited_data():
    data = [
        DataEvidence(kind="test_ordered", item="Basic metabolic panel", quote="BMP ordered"),
        DataEvidence(kind="test_result", item="basic metabolic panel", quote="BMP reviewed"),
        DataEvidence(kind="test_result", item="Urinalysis", quote="UA reviewed"),
    ]
    em = EmReview(code="99309", data=data)
    assert [why for _, _, why in _why(em, "data")] == ["", "counted_once", ""]
    assert count_evidence(em).data == "Low"


def test_staff_are_an_independent_historian_only_when_the_patient_cannot_give_the_history():
    staff = DataEvidence(kind="independent_historian", item="history", source="nursing staff", quote="Per staff")
    unable = staff.model_copy(update={"reason_quote": "Limited by dementia"})
    family = DataEvidence(kind="independent_historian", item="history", source="daughter", quote="Per daughter")
    assert count_evidence(EmReview(code="99309", data=[staff])).data == "Straightforward"
    assert count_evidence(EmReview(code="99309", data=[unable])).data == "Low"
    assert count_evidence(EmReview(code="99309", data=[family])).data == "Low"


def test_time_counts_only_as_a_total_time_statement_naming_its_minutes():
    total = EmReview(code="99309", time_minutes=35, time_quote="Total time on the date of service: 35 minutes.")
    face = EmReview(code="99309", time_minutes=35, time_quote="35 minutes face to face counseling.")
    assert (count_evidence(total).minutes, count_evidence(face).minutes) == (35, None)
    assert is_total_time("I spent a total of 40 minutes today", 40) is True
    assert is_total_time("Total time 40 minutes", 45) is False


def test_a_time_statement_repeated_across_patients_does_not_count():
    total = EmReview(code="99309", time_minutes=35, time_quote="Total time on the date of service: 35 minutes.")

    counted = count_evidence(total, templated_time=True)

    assert counted.minutes is None
    assert [(item.counted, item.why) for item in counted.items if item.element == "time"] == [(False, "templated_time")]


def test_a_named_drug_must_appear_in_its_own_quote():
    assert is_named_drug("Metoprolol", "Increase metoprolol to 50 mg") is True
    assert is_named_drug("metoprolol", "Increase the beta blocker") is False
    assert is_named_drug("medications", "Continue medications") is False


@pytest.mark.parametrize(
    "plan",
    [
        "Continue current medications and monitor.",
        "Will continue to monitor closely.",
        "Continue current treatment plan, follow up in 2 weeks.",
        "Continue current meds for hypertension.",
    ],
)
def test_a_plan_of_generic_words_in_any_order_is_not_a_plan_of_its_own(plan):
    em = EmReview(code="99309", problems=[_problem("Hypertension", "chronic_progressing", plan)])
    assert (count_evidence(em).problems, _why(em, "problems")[0][2]) == ("Low", "generic_plan")
    pair = EmReview(
        code="99309",
        problems=[_problem("Hypertension", "stable_chronic", plan), _problem("Gout", "stable_chronic", plan)],
    )
    assert count_evidence(pair).problems == "Low"


def test_the_same_problem_listed_twice_counts_once_at_its_best():
    listed = _problem("Hypertension", "stable_chronic")
    planned = _problem("hypertension", "stable_chronic", "continue lisinopril 10 mg daily")
    em = EmReview(code="99309", problems=[listed, planned, planned])
    assert count_evidence(em).problems == "Low"
    assert [(counted, why) for _, counted, why in _why(em, "problems")] == [
        (False, "counted_once"),
        (True, ""),
        (False, "counted_once"),
    ]


@pytest.mark.parametrize(
    ("quote", "minutes", "total"),
    [
        ("Total cholesterol 210. Spent 45 minutes counseling on diet.", 45, False),
        ("Total time 25 minutes; seen 45 minutes after arrival.", 45, False),
        ("Total time 25 minutes; seen 45 minutes after arrival.", 25, True),
        ("Total time: 30 minutes, of which 16 minutes counseling.", 16, False),
        ("I spent 35 minutes in total.", 35, True),
        ("Total: 35 minutes.", 35, True),
        ("Total time on the date of the visit: 92 minutes, including review of 3 years of records.", 92, True),
    ],
)
def test_time_counts_only_the_minutes_the_total_time_statement_names(quote, minutes, total):
    assert is_total_time(quote, minutes) is total


@pytest.mark.parametrize("source", ["RN", "LPN on the unit", "DON", "caregiver", "the patient's mother"])
def test_facility_nurses_and_informal_caregivers_are_not_an_outside_discussion(source):
    item = DataEvidence(kind="external_discussion", item="plan of care", source=source, quote="Discussed")
    em = EmReview(code="99309", data=[item])
    assert (count_evidence(em).data, _why(em, "data")[0][2]) == ("Straightforward", "not_external")
    outside = item.model_copy(update={"source": "Dr. Patel, cardiology"})
    assert count_evidence(EmReview(code="99309", data=[outside])).data == "Moderate"


def test_the_patient_is_never_an_independent_historian():
    patient = DataEvidence(kind="independent_historian", item="history", source="patient", quote="Per patient")
    em = EmReview(code="99309", data=[patient])
    assert (count_evidence(em).data, _why(em, "data")[0][2]) == ("Straightforward", "patient_history")
    daughter = patient.model_copy(update={"source": "the patient's daughter"})
    assert count_evidence(EmReview(code="99309", data=[daughter])).data == "Low"


@pytest.mark.parametrize(
    ("effect", "drug", "decision", "assessed"),
    [
        ("Continue sertraline 50 mg daily for anxiety", "sertraline", "continue", False),
        ("Chronic pain", "gabapentin", "continue", False),
        ("Seizure disorder", "levetiracetam", "continue", False),
        ("No seizures since the last visit", "levetiracetam", "continue", True),
        ("Pain 3/10 on the current dose", "gabapentin", "continue", True),
        ("Mood stable", "sertraline", "continue", True),
        ("New burning pain in both feet", "gabapentin", "start", True),
    ],
)
def test_a_continued_drug_needs_its_symptom_assessed_not_only_named(effect, drug, decision, assessed):
    assert effect_assessed(effect, drug, decision) is assessed
    item = _drug(drug, decision, f"{decision} {drug}", effect)
    assert count_evidence(EmReview(code="99309", risk=[item])).risk == ("Moderate" if assessed else "Low")


@pytest.mark.parametrize(
    ("quote", "risk"),
    [
        ("Code status: DNR", "Straightforward"),
        ("Patient remains DNR.", "Straightforward"),
        ("Goals of care discussed with her daughter, who elected DNR and comfort care.", "High"),
    ],
)
def test_a_code_status_on_record_is_not_a_decision_not_to_resuscitate(quote, risk):
    em = EmReview(code="99310", risk=[RiskEvidence(kind="dnr_or_deescalation", quote=quote)])
    assert count_evidence(em).risk == risk


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("sdoh_limiting", "Diagnosis or treatment limited by social determinants of health"),
        ("hospitalization", "Decision about hospitalization or escalating hospital care"),
        ("otc_drug", "Over-the-counter drugs"),
    ],
)
def test_a_risk_item_without_a_drug_reads_in_words_not_its_kind(kind, label):
    em = EmReview(code="99214", risk=[RiskEvidence(kind=kind, quote="Admit to the hospital for IV antibiotics.")])
    assert _why(em, "risk")[0][0] == label


def test_every_risk_kind_has_words():
    assert set(RISK_KIND_LABELS) == set(RISK_KINDS)
