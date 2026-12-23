import pytest

from app.core.db import SessionFactory
from app.models import Note
from app.services import auto_approval
from app.services.analysis import request_analysis
from app.services.placement import refresh_placement
from tests.api.quality_helpers import matching_report, read_as, read_note, seed_audit, user_id
from tests.api.review_helpers import approve
from tests.builders import patient_named, practice_with_provider, read_next_note

ADMIN_EMAIL = "admin@lakeside.example.com"


async def _status(note_id: str) -> str:
    async with SessionFactory() as db:
        return (await db.get_one(Note, note_id)).status


async def _place(note_id: str) -> None:
    async with SessionFactory() as db:
        await refresh_placement(db, await db.get_one(Note, note_id))
        await db.commit()


async def _auto_approving(harness, icd_catalog, monkeypatch):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, matching_report())
    await seed_audit(note_id, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
    return practice, note_id


@pytest.mark.parametrize("by_a_person", [True, False])
async def test_a_reopened_note_waits_for_a_person_until_bodha_reads_it_again(
    harness, icd_catalog, monkeypatch, by_a_person
):
    practice, note_id = await _auto_approving(harness, icd_catalog, monkeypatch)
    if by_a_person:
        assert (await approve(harness, practice, note_id)).status_code == 200
    else:
        await _place(note_id)
    assert await _status(note_id) == "approved"

    reopened = await harness.client.post(f"/api/notes/{note_id}/reopen", headers=practice.admin)

    assert reopened.json() == {"status": "ready"}
    await _place(note_id)
    assert await _status(note_id) == "ready"

    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        note.status = "queued"
        await request_analysis(db, note, reason="retry")
        await db.commit()
    await read_next_note(harness, icd_catalog, read_as(matching_report(), patient_named(1)))
    assert await _status(note_id) == "approved"
