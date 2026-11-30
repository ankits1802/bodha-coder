from datetime import date

import pytest

from app.ai.contracts import CodeReview, CodeVerdict, EmReview, ManagedDrug, MdmElement, MdmElements, ReviewReport
from app.codes.billing_codes import Code
from app.codes.icd import load_catalog
from app.services.em_support import is_named_drug
from app.services.findings import Finding, build_findings
from app.services.routing import place

NURSING_VISIT = (Code("99309", "CPT"), Code("I10", "ICD-10"), Code("E11.9", "ICD-10"))
CONTINUE_CURRENT = "Hypertension and diabetes stable. Continue current medications."
DOSE_CHANGE = "Increase metoprolol to 50 mg twice daily for heart rate 104."


def _elements(problems: str, data: str, risk: str, risk_reason: str = "") -> MdmElements:
    return MdmElements(
        problems=MdmElement(level=problems, reason="Two stable chronic illnesses."),
        data=MdmElement(level=data, reason="Facility labs reviewed."),
        risk=MdmElement(level=risk, reason=risk_reason),
    )


def _em(code: str = "99309", **fields) -> EmReview:
    values = {
        "mdm_level": "Moderate",
        "mdm_elements": _elements("Moderate", "Low", "Moderate", "Prescription drug management."),
        "justification": "Two chronic illnesses, labs reviewed, drugs managed. Meets 2 of 3 at Moderate.",
        "alternative_code": "99308",
        "alternative_reason": "Data is limited.",
    }
    return EmReview(code=code, **(values | fields))


def _visit(em: EmReview, billed=NURSING_VISIT, review: CodeReview | None = None) -> Finding:
    report = ReviewReport(em=em, code_review=review)
    findings = build_findings(report, billed, load_catalog().for_service_date(date(2026, 11, 25)))
    return next(item for item in findings if item.key == "em")


def test_continue_current_medications_is_not_prescription_drug_management():
    em = _em(
        risk_from_drugs=True,
        drugs_managed=[ManagedDrug(name="current medications", decision="continue", quote=CONTINUE_CURRENT)],
    )
    visit = _visit(em)
    assert (visit.action, visit.code_before, visit.code_after) == ("lower", "99309", "99308")
    assert visit.reasoning.startswith("Billed 99309; the note supports 99308 because the documented MDM is Low")
    assert visit.detail["mdm_elements"]["risk"]["level"] == "Low"
    assert (visit.detail["mdm_level"], visit.detail["rail"], visit.detail["model_code"]) == ("Low", "mdm", "99309")
    assert visit.detail["alternative_code"] is None


def test_a_named_drug_with_a_dose_change_keeps_moderate_risk():
    em = _em(risk_from_drugs=True, drugs_managed=[ManagedDrug(name="metoprolol", decision="change", quote=DOSE_CHANGE)])
    visit = _visit(em)
    assert (visit.action, visit.code_after) == ("keep", "99309")
    assert visit.detail["mdm_elements"]["risk"]["level"] == "Moderate"
    assert visit.detail["rail"] is None


def test_a_code_above_the_models_own_elements_is_brought_down_to_them():
    em = _em("99310", mdm_level="High", mdm_elements=_elements("Moderate", "Moderate", "Low", "Rest and fluids."))
    visit = _visit(em, (Code("99310", "CPT"),))
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99309", "mdm")


def test_documented_time_can_support_the_level_mdm_does_not():
    em = _em(basis="Time", time_minutes=35, mdm_elements=_elements("Low", "Low", "Low", "Rest and fluids."))
    assert (_visit(em).action, _visit(em).code_after) == ("keep", "99309")


def test_time_below_the_level_brings_a_time_based_code_down():
    em = _em(basis="Time", time_minutes=22, mdm_elements=None, mdm_level=None)
    visit = _visit(em)
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99308", "time")
    assert visit.reasoning == (
        "Billed 99309; the note supports 99308 because the documented total time of 22 minutes supports no higher "
        "level."
    )


def test_the_billed_code_review_lowering_the_level_wins_over_a_higher_em_answer():
    review = CodeReview(
        em_reason="Billed 99309 but the data is minimal.",
        items=[CodeVerdict(code="99309", verdict="lower", suggested_code="99308", reason="Data is not documented.")],
    )
    em = _em(mdm_elements=_elements("Moderate", "Moderate", "Moderate", "Prescription drug management."))
    visit = _visit(em, (Code("99309", "CPT"),), review)
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("lower", "99308", "code_review")
    assert visit.reasoning == "Billed 99309; the note supports 99308 because data is not documented."


def test_an_answer_stored_before_the_drug_fields_reads_as_it_did():
    em = _em(mdm_elements=_elements("Moderate", "Low", "Moderate", "Prescription drug management."))
    visit = _visit(em)
    assert (visit.action, visit.code_after, visit.detail["rail"]) == ("keep", "99309", None)
    assert visit.detail["alternative_code"] == "99308"


def test_a_one_level_drop_stays_with_the_coder():
    em = _em(risk_from_drugs=True)
    placed = place([_visit(em)], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.headline) == ("coder", "Billed too high")


@pytest.mark.parametrize(
    ("drug", "named"),
    [
        (ManagedDrug(name="Metoprolol", decision="change", quote=DOSE_CHANGE), True),
        (ManagedDrug(name="meds", decision="continue", quote="Continue meds."), False),
        (ManagedDrug(name="Current Medications", decision="continue", quote=CONTINUE_CURRENT), False),
        (ManagedDrug(name="lisinopril", decision="continue", quote=CONTINUE_CURRENT), False),
        (ManagedDrug(name="metoprolol", decision="", quote=DOSE_CHANGE), False),
    ],
)
def test_a_managed_drug_is_named_in_its_own_quote_with_a_decision(drug, named):
    assert is_named_drug(drug) is named
