from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ApprovedClaim, Decision, Note
from app.services.compliance_clearance import clear_note
from app.services.placement import refresh_placement
from tests.api.quality_helpers import matching_report, read_note, user_id
from tests.api.review_helpers import decide, note_detail
from tests.builders import DOCUMENTED, practice_with_provider, reviewed_note
from tests.em_reports import em_at

KEEP_VISIT = {"choices": {"em": "keep"}, "reasons": {"em": DOCUMENTED}}
DIAGNOSES = "I10, E11.9, N18.30"
ADMIN_EMAIL = "admin@lakeside.example.com"


async def _two_levels_too_high(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    low = matching_report().model_copy(update={"em": em_at("99213", "Low", justification="Low decision-making.")})
    note_id = await read_note(harness, practice, icd_catalog, 1, low)
    note = (await note_detail(harness, practice, note_id))["note"]
    assert (note["lane"], note["lane_reason"], note["headline"]) == (
        "compliance",
        "levels_too_high",
        "2 levels too high",
    )
    return practice, note_id


async def _edit(harness, practice, note_id: str, visit: str) -> dict:
    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes",
        headers=practice.admin,
        json={"codes": f"{visit}, {DIAGNOSES}", "reason": DOCUMENTED},
    )
    assert edited.status_code == 200, edited.text
    return edited.json()["note"]


async def test_confirming_the_supported_code_bills_it_after_a_coder_kept_the_billed_one(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await decide(harness, practice, note_id, KEEP_VISIT)).status_code == 200
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        note.flag_reason = "Check the level"
        await refresh_placement(db, note)
        await db.commit()

    confirmed = await harness.client.post(
        f"/api/notes/{note_id}/compliance", headers=practice.admin, json={"decision": "confirm"}
    )

    assert confirmed.status_code == 200, confirmed.text
    async with SessionFactory() as db:
        claim = (await db.scalars(select(ApprovedClaim).where(ApprovedClaim.note_id == note_id))).one()
        visit = select(Decision.choice).where(Decision.note_id == note_id, Decision.suggestion_key == "em")
        choices = (await db.scalars(visit.order_by(Decision.created_at))).all()
    assert claim.content["em"]["code"] == "99214"
    assert choices == ["keep", "accept"]


async def test_editing_the_billed_codes_does_not_take_a_note_out_of_compliance(harness, icd_catalog):
    practice, note_id = await _two_levels_too_high(harness, icd_catalog)

    for visit in ("99214", "99213"):
        note = await _edit(harness, practice, note_id, visit)
        assert (note["lane"], note["lane_reason"], note["headline"]) == (
            "compliance",
            "levels_too_high",
            "2 levels too high",
        )


async def test_a_note_compliance_cleared_stays_cleared_when_its_billed_code_is_edited_down(harness, icd_catalog):
    practice, note_id = await _two_levels_too_high(harness, icd_catalog)
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        clear_note(note, await user_id(ADMIN_EMAIL))
        await refresh_placement(db, note)
        await db.commit()

    assert (await _edit(harness, practice, note_id, "99214"))["lane"] == "coder"
    assert (await _edit(harness, practice, note_id, "99213"))["lane"] == "approve"
