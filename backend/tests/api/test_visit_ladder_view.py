from tests.api.review_helpers import note_detail
from tests.builders import reviewed_note


async def test_the_note_view_sends_the_ladder_of_the_visit_family(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    detail = await note_detail(harness, practice, note_id)

    visit = next(finding for finding in detail["findings"] if finding["kind"] == "em")
    ladder = detail["visit_ladder"]
    codes = [level["code"] for level in ladder["levels"]]
    assert ladder["family"] == "Office visit, established patient"
    assert codes == ["99211", "99212", "99213", "99214", "99215"]
    assert visit["code_before"] in codes
    assert ladder["mdm_steps"] == ["Straightforward", "Low", "Moderate", "High"]
