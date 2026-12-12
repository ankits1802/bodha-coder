from types import SimpleNamespace

from sqlalchemy import func, select, update

from app.core.db import SessionFactory
from app.models import ApprovedClaim, Note, Provider
from app.services import auto_approval
from app.services.audit_guard import AUDIT_NOTE_REFUSAL
from app.services.claim_exports import approved_unexported
from tests.api.audit_helpers import project_id, read_audit_note, stored_note
from tests.api.quality_helpers import matching_report
from tests.builders import practice_with_provider


async def _audit_note(harness, icd_catalog, report=None):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    return practice, await read_audit_note(harness, practice, icd_catalog, project, 1, report=report)


async def _snapshots() -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(ApprovedClaim.id))) or 0


async def test_an_audit_note_is_read_into_no_lane_never_sampled_and_kept_out_of_the_queue(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)

    note = await stored_note(note_id)
    queue = (await harness.client.get("/api/notes", headers=practice.admin)).json()

    assert (note.status, note.lane, note.lane_reason, note.sampleable) == ("ready", None, None, False)
    assert (note.level_group, note.headline) == ("billed_higher", "Billed too high")
    assert queue["items"] == [] and queue["all_total"] == 0
    assert all(counts["total"] == 0 for counts in queue["groups"].values())


async def test_approving_an_audit_note_one_by_one_or_in_bulk_is_refused(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    one = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    many = await harness.client.post("/api/notes/approve", headers=practice.admin, json={"note_ids": [note_id]})

    assert (one.status_code, one.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert many.json() == {"approved": []}
    assert (await stored_note(note_id)).status == "ready"
    assert await _snapshots() == 0


async def test_a_compliance_decision_on_an_audit_note_is_refused(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(lane="compliance", lane_reason="audit_risk"))
        await db.commit()

    confirmed = await harness.client.post(
        f"/api/notes/{note_id}/compliance", headers=practice.admin, json={"decision": "confirm"}
    )

    assert (confirmed.status_code, confirmed.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert await _snapshots() == 0


async def test_auto_approval_passes_over_an_audit_note_it_would_otherwise_take(harness, icd_catalog, monkeypatch):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    async def eligible(db, provider):
        return SimpleNamespace(eligible=True)

    monkeypatch.setattr(auto_approval, "provider_eligibility", eligible)
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
    async with SessionFactory() as db:
        await db.execute(update(Provider).values(auto_approve=True))
        await db.execute(update(Note).where(Note.id == note_id).values(lane="approve", lane_reason="matches"))
        await db.commit()
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        assert await auto_approval.auto_approve_eligible(db, note) is False
        note.project_id = None
        assert await auto_approval.auto_approve_eligible(db, note) is True
        await db.rollback()


async def test_an_audit_note_marked_approved_is_still_never_billed_or_exported(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(status="approved"))
        await db.commit()
    async with SessionFactory() as db:
        assert (await db.execute(approved_unexported(practice.id))).all() == []

    billing = await harness.client.get("/api/billing", headers=practice.admin)

    assert billing.status_code == 200
    assert all(item["id"] != note_id for item in billing.json()["items"])
