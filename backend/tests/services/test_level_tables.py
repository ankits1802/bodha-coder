from app.ai.contracts import DataEvidence, EmReview, ProblemEvidence, RiskEvidence
from app.codes.billing_codes import Code
from app.services.em_evidence import count_evidence
from app.services.level_tables import checklist_marks, level_recommendation
from app.services.visit_level import em_finding

PROGRESSING = ProblemEvidence(
    name="Hypertension",
    category="chronic_progressing",
    assessment_quote="Hypertension above goal",
    plan_quote="start amlodipine 5 mg daily",
)
AMLODIPINE = RiskEvidence(
    kind="prescription_drug",
    drug="amlodipine",
    decision="start",
    quote="start amlodipine 5 mg daily",
    effect_quote="BP 150/92",
)
OTC = RiskEvidence(kind="otc_drug", quote="acetaminophen 650 mg as needed")
HISTORIAN = DataEvidence(kind="independent_historian", item="history", source="daughter", quote="History from daughter")


def _components(em: EmReview, billed: str) -> dict[str, str | None]:
    visit = em_finding(em, (Code(billed, "CPT"),))
    return {row["element"]: row["component"] for row in visit.detail["levels"]}


def test_each_table_is_present_absent_or_not_required_at_the_billed_level_as_the_coders_mark_it():
    both = EmReview(code="99309", problems=[PROGRESSING], risk=[AMLODIPINE])
    assert _components(both, "99309") == {
        "problems": "present",
        "data": "not_required",
        "risk": "present",
        "time": None,
    }
    one = EmReview(code="99309", problems=[PROGRESSING], risk=[OTC])
    assert _components(one, "99309") == {"problems": "present", "data": "absent", "risk": "absent", "time": None}


def test_the_checklist_marks_yes_for_each_row_the_counted_evidence_shows():
    counted = count_evidence(EmReview(code="99309", problems=[PROGRESSING], data=[HISTORIAN], risk=[AMLODIPINE]))
    marked = {(row["table"], row["item"]) for row in checklist_marks(counted) if row["mark"] == "yes"}
    assert marked == {
        ("Table A", "2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem"),
        ("Table B", "Independent Historian"),
        ("Table C", "Prescription drug management / minor procedure"),
    }
    assert len(checklist_marks(counted)) == 10


def test_two_stable_chronic_illnesses_mark_the_moderate_problems_row():
    stable = [
        ProblemEvidence(name=name, category="stable_chronic", assessment_quote=f"{name}, stable")
        for name in ("Hypothyroidism", "Hyperlipidemia")
    ]
    marks = {
        row["item"]: row["mark"] for row in checklist_marks(count_evidence(EmReview(code="99309", problems=stable)))
    }
    assert marks["2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem"] == "yes"
    assert marks["Stable / uncomplicated"] == "yes"


def test_the_recommendation_follows_the_coders_template_for_the_tables_short_of_the_level():
    counted = count_evidence(EmReview(code="99309", problems=[PROGRESSING], risk=[OTC]))
    assert level_recommendation(counted, "99308", "99309", conventions=True) == (
        "Documentation supports only Low MDM – 99308. To meet Moderate MDM, document: Table B (any one element "
        "should qualify): (i) any combination of three of: review of prior external notes from each unique source, "
        "review of the result of each unique test, ordering of each unique test, assessment requiring an independent "
        "historian (ii) independent interpretation of a test performed by another physician or other qualified "
        "health care professional (not separately reported) (iii) discussion of management or test interpretation "
        "with an external physician, other qualified health care professional or appropriate source (not separately "
        "reported); and/or Table C (any one element should qualify): (i) prescription drug management (ii) decision "
        "regarding minor surgery with identified patient or procedure risk factors (iii) decision regarding elective "
        "major surgery without identified patient or procedure risk factors (iv) diagnosis or treatment "
        "significantly limited by social determinants of health. Document only work actually done at this visit."
    )
    assert level_recommendation(counted, "99308", "99308", conventions=True) is None
    assert level_recommendation(counted, None, "99309", conventions=True) is None


def test_the_high_tables_name_multiple_morbidities_only_while_the_practice_counts_them():
    counted = count_evidence(EmReview(code="99309", problems=[PROGRESSING], risk=[AMLODIPINE]))
    with_convention = level_recommendation(counted, "99309", "99310", conventions=True) or ""
    without = level_recommendation(counted, "99309", "99310", conventions=False) or ""
    assert with_convention.startswith("Documentation supports only Moderate MDM – 99309. To meet High MDM, document:")
    assert "Table B (any two elements should qualify)" in with_convention
    assert with_convention.count("multiple morbidities requiring intensive management") == 2
    assert "multiple morbidities" not in without
