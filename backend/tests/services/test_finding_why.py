import pytest

from app.ai.contracts import EmReview, ProblemEvidence, RiskEvidence
from app.codes.billing_codes import Code
from app.codes.mdm import ELEMENT_NEEDS
from app.services.finding import Finding
from app.services.finding_why import with_why
from app.services.visit_level import em_finding

PROBLEMS = [
    ProblemEvidence(
        name="Hypothyroidism",
        category="stable_chronic",
        assessment_quote="Hypothyroidism, stable",
        plan_quote="continue levothyroxine 75 mcg daily",
    ),
    ProblemEvidence(
        name="Hyperlipidemia",
        category="stable_chronic",
        assessment_quote="Hyperlipidemia, stable",
        plan_quote="continue atorvastatin 40 mg nightly",
    ),
]
BARE = RiskEvidence(kind="prescription_drug", drug="atorvastatin", decision="continue", quote="continue atorvastatin")


def _rule_ids(finding: Finding) -> list[str]:
    return [rule["id"] for rule in finding.detail["why"]["rules"]]


def test_the_visit_level_cites_the_mdm_rows_it_rests_on_and_what_would_support_the_billed_level():
    em = EmReview(code="99309", problems=PROBLEMS, risk=[BARE], alternative_code="99307", alternative_reason="")
    visit = em_finding(em, (Code("99309", "CPT"),))
    why = visit.detail["why"]
    assert _rule_ids(visit) == [
        "mdm.problems.moderate",
        "mdm.data.straightforward",
        "mdm.risk.low",
        "mdm.two_of_three",
        "em.nursing_facility",
        "em.guide",
    ]
    assert why["quotes"] == [
        "Hypothyroidism, stable",
        "continue levothyroxine 75 mcg daily",
        "Hyperlipidemia, stable",
        "continue atorvastatin 40 mg nightly",
        "continue atorvastatin",
    ]
    assert why["alternatives"] == [
        {"code": "99309", "why": "Above what the verified evidence supports"},
        {"code": "99307", "why": "Below what the verified evidence supports"},
    ]


def test_what_would_change_a_billed_higher_level_is_the_coders_recommendation_with_the_time_option_in_it():
    em = EmReview(code="99309", problems=PROBLEMS, risk=[BARE], alternative_code="99307", alternative_reason="")
    visit = em_finding(em, (Code("99309", "CPT"),))
    assert visit.detail["why"]["would_change"] == [
        "Documentation supports only Low MDM – 99308. To meet Moderate MDM, document: Table B (any one element "
        "should qualify): (i) any combination of three of: review of prior external notes from each unique source, "
        "review of the result of each unique test, ordering of each unique test, assessment requiring an independent "
        "historian (ii) independent interpretation of a test performed by another physician or other qualified "
        "health care professional (not separately reported) (iii) discussion of management or test interpretation "
        "with an external physician, other qualified health care professional or appropriate source (not separately "
        "reported); and/or Table C (any one element should qualify): (i) prescription drug management (ii) decision "
        "regarding minor surgery with identified patient or procedure risk factors (iii) decision regarding elective "
        "major surgery without identified patient or procedure risk factors (iv) diagnosis or treatment "
        "significantly limited by social determinants of health. Or document a total time of 30 minutes or more on "
        "the date of service. Document only work actually done at this visit."
    ]
    assert visit.detail["recommendation"] == visit.detail["why"]["would_change"][0]
    assert visit.detail["gaps"] == [
        {"elements": ["data"], "needs": [ELEMENT_NEEDS["data"]["Moderate"]]},
        {"elements": ["risk"], "needs": [ELEMENT_NEEDS["risk"]["Moderate"]]},
        {"elements": ["time"], "needs": ["a total time of 30 minutes or more on the date of service"]},
    ]


def test_a_billed_code_of_another_family_is_not_called_above_or_below_the_evidence():
    visit = em_finding(EmReview(code="99309", problems=PROBLEMS, risk=[BARE]), (Code("99213", "CPT"),))
    assert (visit.action, visit.code_after) == ("replace", "99308")
    assert visit.detail["why"]["alternatives"] == [
        {"code": "99213", "why": "A different family of visit codes from the one the note supports"},
        {"code": "99309", "why": "Above what the verified decision making supports"},
    ]


def test_a_visit_level_that_cannot_be_confirmed_says_what_would_confirm_it():
    visit = em_finding(EmReview(code="99309"), (Code("99309", "CPT"),))
    assert _rule_ids(visit) == ["mdm.two_of_three", "em.nursing_facility", "em.guide"]
    assert visit.detail["why"]["would_change"] == [
        "an assessment of each problem addressed that evaluates or treats it at this visit, or a total time "
        "statement for the date of service"
    ]


@pytest.mark.parametrize(
    ("finding", "rules"),
    [
        (
            Finding("diagnosis", "dx:E11.9", "replace", "Diabetes", "The note documents E11.65.", "E11.9", "E11.65"),
            ["icd.specificity"],
        ),
        (Finding("diagnosis", "dx:I10", "remove", "Hypertension", "Not found.", "I10"), ["icd.coexisting"]),
        (Finding("diagnosis", "dx:I10", "keep", "Hypertension", "", "I10"), ["icd.coexisting"]),
        (
            Finding("diagnosis", "dx:J18.9", "ask", "Pneumonia", "", "J18.9", detail={"status": "suspected"}),
            ["icd.uncertain"],
        ),
        (
            Finding("diagnosis", "dx:N18.9", "ask", "CKD", "", "N18.9", detail={"status": "needs_specificity"}),
            ["icd.specificity"],
        ),
        (Finding("diagnosis", "dx:E11.2", "review", "Not billable", "", "E11.2"), ["icd.release"]),
        (
            Finding("modifier", "modifier:25", "add", "25", "", "99213", "99213-25", detail={"modifier": "25"}),
            ["modifier.25"],
        ),
        (
            Finding("modifier", "modifier:95", "add", "95", "", "99214", "99214-95", detail={"modifier": "95"}),
            ["modifier.telehealth"],
        ),
        (Finding("code_review", "addon:G2211", "add", "Complexity", "", None, "G2211"), ["addon.complexity"]),
        (Finding("code_review", "addon:99417", "add", "Prolonged", "", None, "99417"), ["addon.prolonged"]),
        (Finding("code_review", "addon:96127", "add", "Screening", "", None, "96127"), ["addon.documented"]),
        (
            Finding("code_review", "listed:96127", "add", "Screening", "", None, "96127"),
            ["practice.listed", "addon.documented"],
        ),
        (
            Finding("code_review", "cpt:99999", "review", "Not a CMS code for this date", "", "99999"),
            ["cpt.code_set"],
        ),
        (
            Finding("code_review", "cpt:J1100", "info", "Not priced on the physician fee schedule", "", "J1100"),
            ["cpt.fee_schedule"],
        ),
        (
            Finding(
                "code_review", "cpt:93000", "review", "Procedure code", "", "93000", detail={"keep_with_reason": True}
            ),
            ["cpt.bundling"],
        ),
    ],
)
def test_every_suggested_code_names_the_rule_it_rests_on(finding, rules):
    assert _rule_ids(with_why([finding])[0]) == rules


def test_a_replaced_code_is_the_alternative_that_lost_and_a_removed_diagnosis_says_what_would_keep_it():
    replaced = with_why([Finding("diagnosis", "dx:E11.9", "replace", "Diabetes", "Less specific.", "E11.9", "E11.65")])
    assert replaced[0].detail["why"]["alternatives"] == [{"code": "E11.9", "why": "Less specific."}]
    removed = with_why([Finding("diagnosis", "dx:I10", "remove", "Hypertension", "Not found.", "I10")])
    assert removed[0].detail["why"]["would_change"] == [
        "an assessment of this condition with its monitoring, evaluation or treatment at this visit"
    ]


def test_findings_that_suggest_no_code_get_no_why():
    summary = Finding("diagnosis", "hcc", "info", "Risk adjustment", "", detail={"available": False})
    query = Finding("cdi_query", "level:risk", "ask", "Question", "", detail={"options": []})
    assert [item.detail for item in with_why([summary, query])] == [{"available": False}, {"options": []}]
