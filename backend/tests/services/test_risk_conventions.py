import pytest

from app.ai.contracts import EmReview, ProblemEvidence, RiskEvidence
from app.codes.mdm import RISK_KIND_LABELS, RISK_LEVELS
from app.services.em_evidence import count_evidence
from app.services.morbidities import active_change
from app.services.wound_risk import debrides_many_wounds

SERIOUS = [
    ProblemEvidence(
        name="Heart failure",
        category="chronic_progressing",
        assessment_quote="Heart failure with 3 kg weight gain and edema",
        plan_quote="increase furosemide to 40 mg twice daily, daily weights",
    ),
    ProblemEvidence(
        name="Pneumonia",
        category="acute_systemic",
        assessment_quote="Pneumonia with fever 101.4",
        plan_quote="start ceftriaxone IV daily, chest x-ray ordered",
    ),
    ProblemEvidence(
        name="Type 2 diabetes",
        category="chronic_progressing",
        assessment_quote="Type 2 diabetes, glucose 320",
        plan_quote="increase insulin glargine to 24 units at bedtime",
    ),
]
MORBIDITIES = ProblemEvidence(
    name="Multiple morbidities",
    category="multiple_morbidities_intensive",
    assessment_quote="Heart failure, pneumonia and uncontrolled diabetes, each needing close management",
)
MORBIDITY_RISK = RiskEvidence(
    kind="multiple_morbidities_intensive", quote="Heart failure, pneumonia and uncontrolled diabetes, each needing"
)
WOUNDS = "Sharp debridement to bone of four chronic pressure wounds today"


def _why(em: EmReview, element: str, **options) -> list[tuple[str, bool, str]]:
    found = count_evidence(em, **options).items
    return [(item.kind, item.counted, item.why) for item in found if item.element == element]


def _with_plans(*plans: str) -> list[ProblemEvidence]:
    return [item.model_copy(update={"plan_quote": plan}) for item, plan in zip(SERIOUS, plans, strict=True)]


@pytest.mark.parametrize(
    ("quote", "shown"),
    [
        (WOUNDS, True),
        ("Excisional debridement down to bone of 5 chronic sacral and heel ulcers", True),
        ("No debridement needed for the four chronic wounds; bone not exposed", False),
        ("Santyl for enzymatic debridement of four chronic wounds down to bone", False),
        ("86 yo with chronic wound, excisional debridement to bone", False),
        ("Wound 4: sharp debridement to bone of chronic sacral ulcer", False),
        ("Sharp debridement to bone of three chronic wounds", False),
        ("Sharp debridement of four chronic wounds", False),
        ("Sharp debridement to bone of four wounds", False),
        ("Minimum of 4+ chronic wounds in severe intensity for bone debridement", False),
        ("Wound 4 x 3 cm debrided", False),
    ],
)
def test_wound_debridement_needs_four_counted_chronic_wounds_bone_and_a_sharp_debridement_not_refused(quote, shown):
    assert debrides_many_wounds(quote) is shown
    em = EmReview(code="99310", risk=[RiskEvidence(kind="chronic_wound_debridement", quote=quote)])
    assert count_evidence(em).risk == ("High" if shown else "Straightforward")
    assert _why(em, "risk")[0][2] == ("" if shown else "wounds_not_shown")


def test_the_practice_high_risk_example_reads_in_words():
    assert RISK_LEVELS["chronic_wound_debridement"] == "High"
    assert RISK_KIND_LABELS["chronic_wound_debridement"] == "Bone debridement of four or more severe chronic wounds"


@pytest.mark.parametrize(
    ("kind", "quote", "counted"),
    [
        ("iv_fluids", "Start normal saline at 75 mL per hour", True),
        ("iv_fluids", "Encourage oral fluids", False),
        ("medication_review", "Medications reviewed and reconciled", True),
        ("medication_review", "Continue current medications", False),
        ("medication_review", "Patient seen at bedside", False),
        ("referral", "Refer to podiatry for nail care", True),
        ("referral", "Follow up in one month", False),
    ],
)
def test_iv_fluids_a_medication_review_and_a_referral_are_low_risk_when_the_quote_shows_them(kind, quote, counted):
    em = EmReview(code="99308", risk=[RiskEvidence(kind=kind, quote=quote)])
    assert count_evidence(em).risk == ("Low" if counted else "Straightforward")
    assert _why(em, "risk") == [(kind, counted, "" if counted else "kind_not_shown")]


@pytest.mark.parametrize(
    ("kind", "quote"),
    [
        ("iv_fluids", "Start normal saline at 75 mL per hour"),
        ("medication_review", "Medications reviewed and reconciled"),
        ("referral", "Refer to podiatry for nail care"),
        ("chronic_wound_debridement", WOUNDS),
    ],
)
def test_the_coders_risk_rows_count_only_while_the_practice_keeps_its_coders_conventions(kind, quote):
    em = EmReview(code="99310", risk=[RiskEvidence(kind=kind, quote=quote)])
    assert count_evidence(em, conventions=False).risk == "Straightforward"
    assert _why(em, "risk", conventions=False) == [(kind, False, "convention_off")]


@pytest.mark.parametrize(
    ("plan", "drugs", "changed"),
    [
        ("increase furosemide to 40 mg twice daily", frozenset(), True),
        ("start ceftriaxone 1 g IV daily", frozenset(), True),
        ("order chest x-ray and CBC today", frozenset(), True),
        ("transfer to ER for evaluation", frozenset(), True),
        ("stop lisinopril", frozenset({"lisinopril"}), True),
        ("stop lisinopril", frozenset(), False),
        ("continue current orders", frozenset(), False),
        ("hold metoprolol for SBP less than 100", frozenset({"metoprolol"}), False),
        ("Duonebs q6h prn wheezing", frozenset(), False),
        ("on furosemide since hospitalization", frozenset(), False),
        ("transfers with assist of one", frozenset(), False),
        ("monitor closely", frozenset(), False),
        ("check BMP weekly", frozenset(), False),
        ("admit history reviewed", frozenset(), False),
    ],
)
def test_an_active_change_is_a_drug_changed_a_test_or_iv_therapy_ordered_or_a_transfer_decided(plan, drugs, changed):
    assert active_change(plan, drugs) is changed


def test_multiple_morbidities_count_high_with_three_different_conditions_each_with_its_own_active_change():
    em = EmReview(code="99310", problems=[*SERIOUS, MORBIDITIES])
    assert count_evidence(em).problems == "High"
    assert _why(em, "problems")[-1] == ("multiple_morbidities_intensive", True, "")


def test_multiple_morbidities_count_in_the_problems_table_only_never_as_risk():
    em = EmReview(code="99310", problems=[*SERIOUS, MORBIDITIES], risk=[MORBIDITY_RISK])
    counted = count_evidence(em)
    assert (counted.problems, counted.risk) == ("High", "Straightforward")
    assert _why(em, "risk") == [("multiple_morbidities_intensive", False, "unknown_kind")]


@pytest.mark.parametrize(
    "plans",
    [
        ("continue current orders", "start ceftriaxone IV daily", "increase insulin glargine to 24 units at bedtime"),
        ("hold furosemide for SBP less than 100", "Duonebs q6h prn", "increase insulin glargine to 24 units"),
        ("on furosemide since hospitalization", "transfers with assist", "monitor closely"),
        ("increase furosemide to 40 mg, start ceftriaxone IV, increase glargine to 24 units",) * 3,
    ],
)
def test_multiple_morbidities_do_not_count_on_standing_orders_holds_prn_history_or_one_shared_plan_line(plans):
    em = EmReview(code="99310", problems=[*_with_plans(*plans), MORBIDITIES])
    assert _why(em, "problems")[-1] == ("multiple_morbidities_intensive", False, "not_intensive")
    assert count_evidence(em).problems == "Moderate"


def test_one_condition_written_three_ways_is_one_condition():
    names = ("CHF", "Heart failure", "HFrEF")
    plans = ("increase furosemide to 40 mg daily", "start metolazone 2.5 mg once", "start IV furosemide 40 mg")
    same = [
        ProblemEvidence(
            name=name, category="chronic_progressing", assessment_quote=f"{name} with edema", plan_quote=plan
        )
        for name, plan in zip(names, plans, strict=True)
    ]
    em = EmReview(code="99310", problems=[*same, MORBIDITIES])
    assert _why(em, "problems") == [
        ("chronic_progressing", True, ""),
        ("chronic_progressing", False, "counted_once"),
        ("chronic_progressing", False, "counted_once"),
        ("multiple_morbidities_intensive", False, "not_intensive"),
    ]
    assert count_evidence(em).problems == "Moderate"


def test_multiple_morbidities_apply_to_nursing_facility_and_hospital_visits_only():
    em = EmReview(code="99215", problems=[*SERIOUS, MORBIDITIES])
    assert _why(em, "problems")[-1] == ("multiple_morbidities_intensive", False, "not_facility_visit")
    assert count_evidence(em).problems == "Moderate"
    assert count_evidence(em.model_copy(update={"code": "99233"})).problems == "High"


def test_a_practice_can_switch_its_coders_conventions_off():
    em = EmReview(code="99310", problems=[*SERIOUS, MORBIDITIES])
    assert count_evidence(em, conventions=False).problems == "Moderate"
    assert _why(em, "problems", conventions=False)[-1] == ("multiple_morbidities_intensive", False, "convention_off")
