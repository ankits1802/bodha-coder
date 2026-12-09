from tests.api.review_helpers import note_detail
from tests.builders import marisol_report, reviewed_note

OFFICE_ESTABLISHED = "Office visit, established patient"


async def test_the_note_view_sends_the_ladder_of_the_visit_family(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    detail = await note_detail(harness, practice, note_id)

    visit = next(finding for finding in detail["findings"] if finding["kind"] == "em")
    ladder = detail["visit_ladder"]
    codes = [level["code"] for level in ladder["levels"]]
    assert ladder["family"] == OFFICE_ESTABLISHED
    assert codes == ["99211", "99212", "99213", "99214", "99215"]
    assert visit["code_before"] in codes
    assert ladder["mdm_steps"] == ["Straightforward", "Low", "Moderate", "High"]


async def test_a_suggestion_of_another_family_leaves_the_ladder_on_the_billed_family(harness, icd_catalog):
    report = marisol_report()
    assert report.em is not None
    nursing = report.model_copy(update={"em": report.em.model_copy(update={"code": "99309"})})
    practice, note_id = await reviewed_note(harness, icd_catalog, nursing)

    detail = await note_detail(harness, practice, note_id)

    visit = next(finding for finding in detail["findings"] if finding["kind"] == "em")
    assert (visit["code_before"], visit["code_after"]) == ("99215", "99309")
    assert detail["visit_ladder"]["family"] == OFFICE_ESTABLISHED
