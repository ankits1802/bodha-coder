import pytest

from app.ai.contracts import EmReview, ProblemEvidence, RiskEvidence
from app.codes.mdm import RISK_KIND_LABELS, RISK_LEVELS
from app.services.em_evidence import count_evidence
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
        plan_quote="titrate insulin glargine, glucose checks every 6 hours",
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


def _why(em: EmReview, element: str, **options) -> list[tuple[str, bool, str]]:
    found = count_evidence(em, **options).items
    return [(item.kind, item.counted, item.why) for item in found if item.element == element]


@pytest.mark.parametrize(
    ("quote", "shown"),
    [
        ("Excisional debridement to bone of four chronic pressure wounds", True),
        ("Minimum of 4+ chronic wounds in severe intensity for bone debridement", True),
        ("5 sacral and heel ulcers debrided down to bone today", True),
        ("Stage 4 sacral ulcer, debridement performed", False),
        ("Four chronic wounds, dressing changes daily", False),
        ("Wound 4 x 3 cm debrided", False),
        ("Three chronic wounds debrided to bone", False),
    ],
)
def test_wound_debridement_needs_four_or_more_chronic_wounds_and_a_debridement(quote, shown):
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
        ("iv_fluids", "Encourage oral intake", False),
        ("medication_review", "Medications reviewed and reconciled", True),
        ("medication_review", "Patient seen at bedside", False),
        ("referral", "Refer to podiatry for nail care", True),
        ("referral", "Follow up in one month", False),
    ],
)
def test_iv_fluids_a_medication_review_and_a_referral_are_low_risk_when_the_quote_shows_them(kind, quote, counted):
    em = EmReview(code="99308", risk=[RiskEvidence(kind=kind, quote=quote)])
    assert count_evidence(em).risk == ("Low" if counted else "Straightforward")
    assert _why(em, "risk") == [(kind, counted, "" if counted else "kind_not_shown")]


def test_multiple_morbidities_count_high_with_three_serious_conditions_each_actively_managed():
    em = EmReview(code="99310", problems=[*SERIOUS, MORBIDITIES], risk=[MORBIDITY_RISK])
    counted = count_evidence(em)
    assert (counted.problems, counted.risk) == ("High", "High")
    assert _why(em, "problems")[-1] == ("multiple_morbidities_intensive", True, "")


def test_multiple_morbidities_do_not_count_for_a_long_list_without_intensive_management():
    continued = [item.model_copy(update={"plan_quote": f"continue current care for {item.name}"}) for item in SERIOUS]
    em = EmReview(code="99310", problems=[*continued[:2], *SERIOUS[2:], MORBIDITIES], risk=[MORBIDITY_RISK])
    counted = count_evidence(em)
    assert (counted.problems, counted.risk) == ("Moderate", "Straightforward")
    assert _why(em, "problems")[-1] == ("multiple_morbidities_intensive", False, "not_intensive")
    assert _why(em, "risk") == [("multiple_morbidities_intensive", False, "not_intensive")]


def test_a_practice_can_switch_the_multiple_morbidities_convention_off():
    em = EmReview(code="99310", problems=[*SERIOUS, MORBIDITIES], risk=[MORBIDITY_RISK])
    counted = count_evidence(em, multiple_morbidities=False)
    assert (counted.problems, counted.risk) == ("Moderate", "Straightforward")
    assert _why(em, "risk", multiple_morbidities=False) == [("multiple_morbidities_intensive", False, "convention_off")]
