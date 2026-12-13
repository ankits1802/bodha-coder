import pytest

from app.ai.contracts import DiagnosisFinding, EmReview, MeatElement, MeatElements, ProblemEvidence, RiskEvidence
from app.ai.evidence import verified_em
from app.services.em_evidence import count_evidence
from app.services.em_problems import assessment_evaluates

GS56_NOTE = (
    "Assessment and plan: 1. Type 2 diabetes, A1c 6.8% at goal: continue metformin 500 mg twice daily, tolerating it "
    "without stomach upset. 2. Hypertension, stable, BP 128/74 today."
)
DIABETES = ProblemEvidence(
    name="Type 2 diabetes",
    category="stable_chronic",
    status="at goal",
    assessment_quote="Type 2 diabetes, A1c 6.8% at goal",
    plan_quote="continue metformin 500 mg twice daily, tolerating it without stomach upset",
)
HYPERTENSION = ProblemEvidence(
    name="Hypertension",
    category="stable_chronic",
    status="stable",
    assessment_quote="Hypertension, stable, BP 128/74 today",
)
METFORMIN = RiskEvidence(
    kind="prescription_drug",
    drug="metformin",
    decision="continue",
    quote="continue metformin 500 mg twice daily",
    effect_quote="A1c 6.8% at goal",
)


def _items(em: EmReview, **options) -> list[tuple[str, str, bool, str]]:
    return [(item.element, item.label, item.counted, item.why) for item in count_evidence(em, **options).items]


@pytest.mark.parametrize(
    ("quote", "name", "evaluates"),
    [
        ("Hypertension, stable", "Hypertension", True),
        ("Chronic kidney disease stage 3a, stable, creatinine 1.3 unchanged", "Chronic kidney disease", True),
        ("Hypothyroidism, TSH 2.1", "Hypothyroidism", True),
        ("Diabetes, will check A1c next week", "Diabetes", True),
        ("Depression, denies low mood or anxiety", "Depression", True),
        ("COPD, worse with exertion", "COPD", True),
        ("HTN", "Hypertension", False),
        ("Hypertension", "Hypertension", False),
        ("History of hypertension", "Hypertension", False),
        ("Hypertension (I10)", "Hypertension", False),
        ("Hyperlipidemia, chronic", "Hyperlipidemia", False),
    ],
)
def test_an_assessment_evaluates_a_problem_with_a_status_a_finding_or_a_decision_never_a_bare_name(
    quote, name, evaluates
):
    assert assessment_evaluates(quote, name) is evaluates


def test_a_problem_the_assessment_evaluates_counts_without_a_plan_of_its_own():
    em = EmReview(code="99308", problems=[DIABETES, HYPERTENSION], risk=[METFORMIN])
    counted = count_evidence(em)
    assert (counted.problems, counted.risk, counted.mdm) == ("Moderate", "Moderate", "Moderate")
    assert _items(em)[:2] == [("problems", "Type 2 diabetes", True, ""), ("problems", "Hypertension", True, "")]


def test_a_bare_listed_name_never_counts_and_says_why():
    listed = [
        ProblemEvidence(name="Hypertension", category="stable_chronic", assessment_quote="HTN"),
        ProblemEvidence(name="Hyperlipidemia", category="stable_chronic", assessment_quote="History of hyperlipidemia"),
    ]
    em = EmReview(code="99309", problems=listed)
    assert count_evidence(em).problems is None
    assert [why for _, _, _, why in _items(em)] == ["no_plan", "no_plan"]


def test_medications_reviewed_beside_a_bare_problem_list_gives_no_visit_level():
    listed = [
        ProblemEvidence(name="Hypertension", category="stable_chronic", assessment_quote="HTN"),
        ProblemEvidence(name="Hypothyroidism", category="stable_chronic", assessment_quote="Hypothyroidism"),
    ]
    reviewed = RiskEvidence(kind="medication_review", quote="Medications reviewed")
    counted = count_evidence(EmReview(code="99309", problems=listed, risk=[reviewed]))
    assert (counted.problems, counted.risk, counted.mdm) == (None, "Low", None)


def test_a_problem_another_professional_manages_does_not_count_on_its_assessment():
    managed = ProblemEvidence(
        name="CKD", category="stable_chronic", assessment_quote="CKD stage 3, stable, followed by nephrology"
    )
    planned = managed.model_copy(update={"plan_quote": "repeat basic metabolic panel in one week"})
    assert _items(EmReview(code="99309", problems=[managed])) == [("problems", "CKD", False, "managed_elsewhere")]
    assert count_evidence(EmReview(code="99309", problems=[managed])).problems is None
    assert _items(EmReview(code="99309", problems=[planned])) == [("problems", "CKD", True, "")]


def test_a_generic_plan_still_pools_to_one_low_problem_at_most():
    generic = ProblemEvidence(
        name="Hypertension", category="chronic_progressing", assessment_quote="HTN", plan_quote="Continue current meds"
    )
    em = EmReview(code="99309", problems=[generic])
    assert _items(em) == [("problems", "Hypertension", False, "generic_plan")]
    assert count_evidence(em).problems == "Low"


def test_a_plan_naming_only_a_condition_or_a_drug_class_is_generic():
    for plan in ("Continue BP meds", "continue diabetes medications", "continue statin"):
        item = ProblemEvidence(name="Hypertension", category="stable_chronic", assessment_quote="HTN", plan_quote=plan)
        assert _items(EmReview(code="99309", problems=[item])) == [("problems", "Hypertension", False, "generic_plan")]


def test_an_evaluated_assessment_counts_even_when_its_plan_is_generic():
    generic = HYPERTENSION.model_copy(update={"plan_quote": "Continue current medications."})
    em = EmReview(code="99309", problems=[generic, DIABETES])
    assert count_evidence(em).problems == "Moderate"


def test_a_plan_quote_not_found_in_the_note_leaves_the_evaluated_assessment_counting():
    missing_plan = HYPERTENSION.model_copy(update={"plan_quote": "increase amlodipine to 10 mg daily"})
    em = verified_em(EmReview(code="99308", problems=[DIABETES, missing_plan], risk=[METFORMIN]), GS56_NOTE)
    assert [(item.field, item.item) for item in em.unverified] == [("plan_quote", "Hypertension")]
    assert count_evidence(em).mdm == "Moderate"


def _supported(name: str, *, assess: str = "", status: str = "supported") -> DiagnosisFinding:
    elements = MeatElements(assess=MeatElement(present=bool(assess), quote=assess, state="met" if assess else "no"))
    return DiagnosisFinding(name=name, icd10="E78.5", status=status, meat_elements=elements, evidence=[assess])


def test_a_supported_diagnosis_missing_from_the_problems_is_shown_not_counted():
    diagnoses = [
        _supported("Hyperlipidemia", assess="LDL 92, at goal on atorvastatin"),
        _supported("Essential hypertension", assess="Hypertension, stable, BP 128/74 today"),
        _supported("Type 2 diabetes mellitus without complications"),
        _supported("Gout", status="needs_specificity"),
    ]
    em = EmReview(code="99308", problems=[DIABETES, HYPERTENSION], risk=[METFORMIN])
    counted = count_evidence(em, diagnoses=diagnoses)
    unlisted = [item for item in counted.items if item.kind == "diagnosis"]
    assert [(item.label, item.counted, item.level, item.why, item.quotes) for item in unlisted] == [
        ("Hyperlipidemia", False, None, "not_listed", ("LDL 92, at goal on atorvastatin",))
    ]
    assert counted.problems == count_evidence(em).problems == "Moderate"


def test_a_diagnosis_the_reading_listed_but_could_not_find_in_the_note_is_not_reported_again():
    em = verified_em(
        EmReview(
            code="99308",
            problems=[ProblemEvidence(name="Gout", category="stable_chronic", assessment_quote="Gout flare resolved")],
        ),
        GS56_NOTE,
    )
    counted = count_evidence(em, diagnoses=[_supported("Gout, unspecified")])
    assert [item.why for item in counted.items if item.kind == "diagnosis"] == []
