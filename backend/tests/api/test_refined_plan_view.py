from app.ai.cdi import CDIGapScanOutput
from tests.api.review_helpers import note_detail
from tests.builders import marisol_report, reviewed_note

REFINED = "1. Chronic kidney disease [stage not documented], stable: [drug and decision not named]."


def _with_cdi() -> object:
    scan = CDIGapScanOutput(
        specificityGaps=[],
        codeLinkingOpportunities=[],
        queryRecommendations=[],
        overallCDIScore=68,
        summaryGuidance="Name the CKD stage.",
        refinedAssessmentPlan=REFINED,
    )
    return marisol_report().model_copy(update={"cdi": scan})


async def test_the_note_view_sends_the_refined_assessment_and_plan_from_the_reading(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _with_cdi())

    cdi = (await note_detail(harness, practice, note_id))["analysis"]["cdi"]

    assert (cdi["refinedAssessmentPlan"], cdi["overallCDIScore"]) == (REFINED, 68)


async def test_a_reading_without_the_cdi_check_sends_no_refined_plan(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    cdi = (await note_detail(harness, practice, note_id))["analysis"]["cdi"]

    assert cdi["refinedAssessmentPlan"] is None
