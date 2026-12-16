import pytest

from app.ai.cdi import CDIGapScanOutput
from app.ai.prompts.cdi import CDI_TASK

SCAN = {
    "specificityGaps": [],
    "codeLinkingOpportunities": [],
    "queryRecommendations": [],
    "overallCDIScore": 70,
    "summaryGuidance": "Name the CKD stage.",
}
REFINED = (
    "1. Chronic kidney disease [stage not documented], eGFR 48, stable: [drug and decision not named].\n"
    "2. Type 2 diabetes with hyperglycemia, A1c 8.4: increase metformin."
)


def test_the_refined_assessment_and_plan_keeps_its_placeholders_and_loses_only_outer_space():
    scan = CDIGapScanOutput.model_validate({**SCAN, "refinedAssessmentPlan": f"\n  {REFINED}   \n"})
    assert scan.refinedAssessmentPlan == REFINED


def test_an_answer_from_before_the_refined_plan_reads_with_none():
    assert CDIGapScanOutput.model_validate(SCAN).refinedAssessmentPlan == ""


@pytest.mark.parametrize(
    "text",
    [
        "1. Hypertension, follow up; supports 99214.",
        "1. Type 2 diabetes (E11.65), increase metformin.",
        "1. COVID-19 (U07.1), isolate for five days.",
        "1. Hypertension: a $45 visit.",
        "1. Hypertension: documented for reimbursement.",
        "1. Hypertension: supports a higher level of service.",
    ],
)
def test_a_refined_plan_that_names_a_code_a_level_or_money_is_not_kept(text):
    assert CDIGapScanOutput.model_validate({**SCAN, "refinedAssessmentPlan": text}).refinedAssessmentPlan == ""


def test_clinical_values_that_look_like_codes_are_kept():
    text = "1. Vitamin B12 deficiency, level 180: start cyanocobalamin 1000 mcg monthly."
    assert CDIGapScanOutput.model_validate({**SCAN, "refinedAssessmentPlan": text}).refinedAssessmentPlan == text


def test_the_cdi_task_asks_for_placeholders_from_the_note_only_and_keeps_the_text_from_the_provider():
    assert "# REFINED ASSESSMENT AND PLAN" in CDI_TASK
    assert "never sent to the provider" in CDI_TASK
    assert "placeholder in square" in CDI_TASK
    assert "Never fill a placeholder with a guess." in " ".join(CDI_TASK.split())
    assert "summaryGuidance and refinedAssessmentPlan" in CDI_TASK
