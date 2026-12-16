from app.ai.audit import AuditChecklistOutput, Examination, ReviewOfSystems
from app.ai.contracts import ReviewReport
from tests.api.review_helpers import note_detail
from tests.builders import marisol_report, practice_with_provider, read_next_note, upload_note


def judged(ros: ReviewOfSystems | None, exam: Examination | None) -> ReviewReport:
    audit = AuditChecklistOutput(
        requiredElements=[],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[],
        overallComplianceScore=90,
        auditSummary="Good.",
        reviewOfSystems=ros,
        examination=exam,
    )
    return marisol_report().model_copy(update={"audit": audit})


async def _detail_after_read(harness, icd_catalog, report: ReviewReport) -> tuple[dict, dict]:
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, billed="99214")).status_code == 200
    note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]
    unread = await note_detail(harness, practice, note_id)
    await read_next_note(harness, icd_catalog, report)
    return unread, await note_detail(harness, practice, note_id)


async def test_note_detail_shows_the_review_of_systems_and_exam_as_the_model_judged_them(harness, icd_catalog):
    exam = Examination(systems=["constitutional", "cardiovascular"], bySystem=True, vitalsOnly=False)
    report = judged(ReviewOfSystems(systems=["respiratory"], bySystem=False, minimal=True), exam)

    unread, read = await _detail_after_read(harness, icd_catalog, report)

    assert unread["documentation"] is None
    assert read["documentation"] == {
        "ros": {"systems": ["respiratory"], "count": 1, "minimal": True, "by_system": False},
        "exam": {
            "systems": ["constitutional", "cardiovascular"],
            "count": 2,
            "vitals_only": False,
            "minimal": True,
            "by_system": True,
        },
    }


async def test_a_note_without_a_review_of_systems_shows_none_and_an_exam_of_vitals_alone(harness, icd_catalog):
    report = judged(None, Examination(systems=[], bySystem=False, vitalsOnly=True))

    _, read = await _detail_after_read(harness, icd_catalog, report)

    assert read["documentation"] == {
        "ros": None,
        "exam": {"systems": [], "count": 0, "vitals_only": True, "minimal": False, "by_system": False},
    }


async def test_a_read_without_an_audit_shows_no_documentation(harness, icd_catalog):
    _, read = await _detail_after_read(harness, icd_catalog, marisol_report())

    assert read["documentation"] is None
