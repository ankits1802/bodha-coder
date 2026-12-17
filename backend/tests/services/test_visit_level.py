import pytest

from app.ai.audit import AuditChecklistOutput, RiskArea
from app.ai.contracts import CodeReview, CodeVerdict, EmReview, ProblemEvidence, RiskEvidence
from app.codes.billing_codes import Code
from app.codes.mdm import ELEMENT_NEEDS
from app.services.findings import visit_findings
from app.services.visit_level import UNCONFIRMED_TITLE, em_finding
from tests.em_reports import em_at

HYPOTHYROIDISM = ProblemEvidence(
    name="Hypothyroidism",
    category="stable_chronic",
    assessment_quote="Hypothyroidism, stable",
    plan_quote="continue levothyroxine 75 mcg daily",
)
HYPERLIPIDEMIA = ProblemEvidence(
    name="Hyperlipidemia",
    category="stable_chronic",
    assessment_quote="Hyperlipidemia, stable",
    plan_quote="continue atorvastatin 40 mg nightly",
)
BARE = RiskEvidence(kind="prescription_drug", drug="levothyroxine", decision="continue", quote="continue levothyroxine")
CHANGED = RiskEvidence(
    kind="prescription_drug",
    drug="lisinopril",
    decision="change",
    effect_quote="systolic readings of 152 to 160",
    quote="increase lisinopril to 20 mg daily",
)
TOTAL_35 = "Total time on the date of service: 35 minutes."


def _em(code: str, risk: RiskEvidence = BARE, **fields) -> EmReview:
    values = {"problems": [HYPOTHYROIDISM, HYPERLIPIDEMIA], "risk": [risk]}
    return EmReview(code=code, **(values | fields))


def _visit(em: EmReview, billed: str, **options):
    return em_finding(em, (Code(billed, "CPT"), Code("E03.9", "ICD-10")), **options)


def _critical_audit() -> AuditChecklistOutput:
    return AuditChecklistOutput(
        requiredElements=[],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[RiskArea(risk="No medical necessity", severity="Critical")],
        overallComplianceScore=50,
        auditSummary="",
    )


def test_a_bare_continue_order_brings_a_billed_99309_down_to_99308():
    visit = _visit(_em("99309"), "99309")
    assert (visit.action, visit.code_before, visit.code_after, visit.default_choice) == (
        "lower",
        "99309",
        "99308",
        "accept",
    )
    assert visit.reasoning.startswith(
        "Billed 99309; the note supports 99308 because the verified decision making is Low"
    )
    assert (visit.detail["verdict"], visit.detail["rail"], visit.detail["mdm_level"]) == ("upcoded", "mdm", "Low")
    levels = {row["element"]: (row["needed"], row["shown"], row["met"]) for row in visit.detail["levels"]}
    assert levels == {
        "problems": ("Moderate", "Moderate", True),
        "data": ("Moderate", "Straightforward", False),
        "risk": ("Moderate", "Low", False),
        "time": (30, None, False),
    }


def test_an_upcoded_visit_lists_what_the_billed_level_needs():
    gaps = _visit(_em("99309"), "99309").detail["gaps"]
    assert gaps == [
        {"elements": ["data"], "needs": [ELEMENT_NEEDS["data"]["Moderate"]]},
        {"elements": ["risk"], "needs": [ELEMENT_NEEDS["risk"]["Moderate"]]},
        {"elements": ["time"], "needs": ["a total time of 30 minutes or more on the date of service"]},
    ]


def test_without_verified_evidence_the_level_is_not_confirmed_and_the_model_code_is_never_used():
    visit = _visit(EmReview(code="99309", justification="Moderate decision making."), "99309")
    assert (visit.action, visit.title, visit.code_after) == ("review", UNCONFIRMED_TITLE, None)
    assert visit.detail["verdict"] == "unconfirmed"
    assert visit.reasoning.startswith("The note has no problem with a verified assessment")


def test_the_lowest_ceiling_wins_the_models_own_code():
    visit = _visit(_em("99308", CHANGED), "99309")
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99308", None)


def test_a_level_held_down_by_the_reading_says_so_and_never_calls_the_billed_code_unsupported():
    visit = _visit(_em("99308", CHANGED), "99309")
    assert visit.reasoning == (
        "Billed 99309; the note supports 99308 because the reading of the note gives 99308 and its verified "
        "evidence reaches 99309; the lower one stands."
    )
    assert visit.detail["why"]["alternatives"] == [
        {"code": "99309", "why": "Within the verified evidence, but above the reading of the note"}
    ]


def test_a_billed_code_review_lowering_the_level_wins():
    review = CodeReview(
        items=[CodeVerdict(code="99309", verdict="lower", suggested_code="99308", reason="Data is not documented.")]
    )
    visit = _visit(_em("99309", CHANGED), "99309", review=review)
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99308", "code_review")
    assert visit.reasoning == "Billed 99309; the note supports 99308 because data is not documented."


def test_a_raise_with_full_evidence_is_suggested_but_kept_by_default():
    visit = _visit(_em("99309", CHANGED), "99308")
    assert (visit.action, visit.code_after, visit.default_choice, visit.detail["verdict"]) == (
        "raise",
        "99309",
        "keep",
        "downcoded",
    )
    assert visit.reasoning.startswith("Billed 99308; the note supports 99309 because the verified decision making")


def test_a_critical_audit_risk_blocks_a_raise():
    visit = _visit(_em("99309", CHANGED), "99308", audit=_critical_audit())
    assert (visit.action, visit.code_after) == ("keep", "99308")
    assert (visit.detail["raise_blocked"], visit.detail["raise_target"]) == ("critical_audit_risk", "99309")


def test_a_verified_total_time_raises_the_visit_one_level_and_the_raise_waits_for_the_coder():
    em = _em("99309", basis="Time", time_minutes=35, time_quote=TOTAL_35)
    visit = _visit(em, "99308")
    assert (visit.action, visit.code_after, visit.default_choice) == ("raise", "99309", "keep")
    assert (visit.detail["mdm_level"], visit.detail["raise_blocked"], visit.detail["raise_target"]) == (
        "Low",
        None,
        None,
    )
    assert visit.reasoning == (
        "Billed 99308; the note supports 99309 because the documented total time of 35 minutes supports 99309."
    )


def test_a_time_statement_copied_across_patients_raises_nothing():
    em = _em("99309", basis="Time", time_minutes=35, time_quote=TOTAL_35)
    visit = _visit(em, "99308", templated_time=True)
    assert (visit.action, visit.code_after, visit.detail["raise_target"]) == ("keep", "99308", None)


def test_a_raise_on_time_goes_one_level_above_the_billed_code_at_most():
    em = _em("99310", basis="Time", time_minutes=50, time_quote="Total time on the date of service: 50 minutes.")
    visit = _visit(em, "99307")
    assert (visit.action, visit.code_after, visit.detail["raise_capped"], visit.detail["raise_target"]) == (
        "raise",
        "99308",
        True,
        "99310",
    )
    assert visit.detail["raise_blocked"] is None


@pytest.mark.parametrize(
    ("read", "minutes", "billed", "raised", "target"),
    [("99215", 45, "99213", "99214", "99215"), ("99214", 45, "99212", "99213", "99214")],
)
def test_a_capped_raise_on_time_gives_the_time_as_its_reason(read, minutes, billed, raised, target):
    quote = f"Total time on the date of service: {minutes} minutes."
    visit = _visit(EmReview(code=read, basis="Time", time_minutes=minutes, time_quote=quote), billed)
    assert (visit.action, visit.code_after, visit.detail["basis"]) == ("raise", raised, "Time")
    assert (visit.detail["raise_capped"], visit.detail["raise_target"]) == (True, target)
    assert visit.reasoning == (
        f"Billed {billed}; the note supports {raised} because the documented total time of {minutes} minutes "
        f"supports {raised}."
    )


def test_a_capped_raise_the_decision_making_reaches_gives_the_decision_making_as_its_reason():
    em = _em("99310", basis="Time", time_minutes=50, time_quote="Total time on the date of service: 50 minutes.")
    visit = _visit(em, "99307")
    assert visit.detail["mdm_level"] == "Low"
    assert visit.reasoning.startswith(
        "Billed 99307; the note supports 99308 because the verified decision making is Low (2 of 3 elements)."
    )


def test_a_critical_audit_risk_blocks_a_raise_on_time_too():
    em = _em("99309", basis="Time", time_minutes=35, time_quote=TOTAL_35)
    visit = _visit(em, "99308", audit=_critical_audit())
    assert (visit.action, visit.code_after, visit.detail["raise_blocked"]) == ("keep", "99308", "critical_audit_risk")


def test_a_raise_goes_one_level_above_the_billed_code_at_most():
    visit = _visit(_em("99309", CHANGED), "99307")
    assert (visit.action, visit.code_after, visit.detail["raise_capped"], visit.detail["raise_target"]) == (
        "raise",
        "99308",
        True,
        "99309",
    )


def test_a_total_time_statement_for_the_date_reaches_the_billed_level():
    visit = _visit(_em("99309", basis="Time", time_minutes=35, time_quote=TOTAL_35), "99309")
    assert (visit.action, visit.code_after, visit.detail["basis"], visit.detail["time_minutes"]) == (
        "keep",
        "99309",
        "Time",
        35,
    )


def test_time_below_the_billed_level_brings_a_visit_without_problems_down():
    em = EmReview(code="99309", basis="Time", time_minutes=22, time_quote="Total time today 22 minutes.")
    visit = _visit(em, "99309")
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99308", "time")
    assert visit.reasoning == (
        "Billed 99309; the note supports 99308 because the documented total time of 22 minutes supports 99308."
    )


@pytest.mark.parametrize("code", ["99304", "99221", "99231", "99234"])
def test_the_lowest_code_that_covers_straightforward_or_low_needs_only_straightforward(code):
    visit = _visit(em_at(code, "Straightforward"), code)
    assert (visit.action, visit.detail["verdict"]) == ("keep", "supported")
    rows = {row["element"]: (row["needed"], row["met"]) for row in visit.detail["levels"] if row["element"] != "time"}
    assert rows == {element: ("Straightforward", True) for element in ("problems", "data", "risk")}


def test_an_upcoded_visit_asks_the_provider_about_each_element_it_lacks():
    findings = visit_findings(_em("99309"), (Code("99309", "CPT"),))
    questions = [item for item in findings if item.kind == "cdi_query"]
    assert [item.key for item in questions] == ["level:data", "level:risk"]
    assert [item.default_choice for item in questions] == ["ask", "ask"]
    assert questions[1].evidence == ("continue levothyroxine",)
