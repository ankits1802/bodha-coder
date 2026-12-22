from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Decision
from app.services.claim_versions import CLAIM_CHANGED, READING_CHANGED
from tests.api.review_helpers import KEEP_I10, approve, decide, keep_i10_with_reason, note_detail
from tests.api.round_helpers import ORANGE, approve_round, check_all, draw, orange_notes
from tests.builders import DOCUMENTED, marisol_report, read_next_note, reviewed_note
from tests.fakes import NOTE_TEXT, text_pdf

VISIT_LINE = [{"code": "99214", "pointers": ["I12.9", "E11.65"]}]


async def _read_replacement(harness, practice, icd_catalog, note_id: str, report=None) -> dict:
    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": ("amended.pdf", text_pdf("Amended after review. " + NOTE_TEXT), "application/pdf")},
    )
    assert replaced.status_code == 200, replaced.text
    await read_next_note(harness, icd_catalog, report)
    return await note_detail(harness, practice, note_id)


def _choice(detail: dict, key: str) -> str:
    [found] = [item for item in detail["findings"] if item["key"] == key]
    return found["choice"]


def _with_diabetic_kidney_disease():
    report = marisol_report()
    codes = {"E11.65": "E11.22"}
    diagnoses = [
        item.model_copy(update={"icd10": codes.get(item.icd10, item.icd10)}) for item in report.diagnoses or []
    ]
    return report.model_copy(update={"diagnoses": diagnoses})


async def test_a_choice_is_kept_when_the_note_read_again_suggests_the_same(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    before = await note_detail(harness, practice, note_id)
    assert _choice(before, "dx:I10") == "accept"
    assert (await keep_i10_with_reason(harness, practice, note_id)).status_code == 200

    after = await _read_replacement(harness, practice, icd_catalog, note_id)

    assert after["analysis"]["id"] != before["analysis"]["id"]
    assert _choice(after, "dx:I10") == "keep"
    assert "I10" in after["claim"]


async def test_a_choice_ends_when_the_note_read_again_suggests_another_change(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    kept = {"choices": {"dx:E11.9": "keep"}, "reasons": {"dx:E11.9": DOCUMENTED}}
    assert (await decide(harness, practice, note_id, kept)).status_code == 200
    assert _choice(await note_detail(harness, practice, note_id), "dx:E11.9") == "keep"

    after = await _read_replacement(harness, practice, icd_catalog, note_id, _with_diabetic_kidney_disease())

    [found] = [item for item in after["findings"] if item["key"] == "dx:E11.9"]
    assert (found["code_after"], found["choice"]) == ("E11.22", "accept")
    assert "E11.9" not in after["claim"] and "E11.22" in after["claim"]


async def test_hand_linked_diagnoses_do_not_carry_over_to_a_replaced_document(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    path = f"/api/notes/{note_id}/pointers"
    body = {"lines": VISIT_LINE, "reason": DOCUMENTED}
    assert (await harness.client.put(path, headers=practice.admin, json=body)).status_code == 200
    linked = (await harness.client.get(path, headers=practice.admin)).json()

    await _read_replacement(harness, practice, icd_catalog, note_id)

    assert (await harness.client.get(path, headers=practice.admin)).json() != linked


async def test_the_claim_approved_is_the_claim_on_the_screen(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    seen = (await note_detail(harness, practice, note_id))["claim_version"]
    assert (await keep_i10_with_reason(harness, practice, note_id)).status_code == 200
    path = f"/api/notes/{note_id}/approve"

    refused = await harness.client.post(path, headers=practice.admin, json={"claim_version": seen})
    current = (await note_detail(harness, practice, note_id))["claim_version"]
    approved = await harness.client.post(path, headers=practice.admin, json={"claim_version": current})

    assert (refused.status_code, refused.json()["message"]) == (409, CLAIM_CHANGED)
    assert (approved.status_code, approved.json()) == (200, {"status": "approved"})


async def test_a_choice_made_on_an_earlier_reading_is_refused(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    seen = (await note_detail(harness, practice, note_id))["analysis"]["id"]
    after = await _read_replacement(harness, practice, icd_catalog, note_id)
    body = {**KEEP_I10, "reasons": {"dx:I10": DOCUMENTED}}

    refused = await decide(harness, practice, note_id, {**body, "analysis_id": seen})
    saved = await decide(harness, practice, note_id, {**body, "analysis_id": after["analysis"]["id"]})

    assert (refused.status_code, refused.json()["message"]) == (409, READING_CHANGED)
    assert saved.status_code == 200, saved.text


async def test_approving_a_round_records_the_visit_choice_it_relied_on(harness, icd_catalog):
    practice, ids = await orange_notes(harness, icd_catalog, 2)
    round_ = await draw(harness, practice, ORANGE)
    await check_all(harness, practice, round_)

    approved = await approve_round(harness, practice, round_["id"])

    assert approved["approved"] == sorted(ids)
    async with SessionFactory() as db:
        rows = (await db.scalars(select(Decision).where(Decision.suggestion_key == "em"))).all()
    assert sorted((row.note_id, row.choice) for row in rows) == [(note_id, "keep") for note_id in sorted(ids)]


async def test_a_request_without_a_claim_version_is_still_accepted(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await approve(harness, practice, note_id)).json() == {"status": "approved"}
