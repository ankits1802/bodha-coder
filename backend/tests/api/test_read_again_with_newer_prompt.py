from sqlalchemy import update

from app.ai.review import PROMPT_VERSION
from app.core.db import SessionFactory
from app.models import Analysis, Note
from tests.builders import maintenance, read_next_note, reviewed_note

PAYER_UNCHANGED = "the payor has not changed since this note was read"


async def _detail(harness, practice, note_id: str) -> dict:
    found = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert found.status_code == 200, found.text
    return found.json()


async def _read_with(note_id: str, version: str) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        note = await db.get_one(Note, note_id)
        await db.execute(update(Analysis).where(Analysis.id == note.current_analysis_id).values(prompt_version=version))
        await db.commit()


async def test_a_note_read_with_an_older_prompt_offers_read_again_and_the_new_read_clears_it(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await _detail(harness, practice, note_id))["analysis"]["outdated"] is False
    await _read_with(note_id, "2026.11.1")

    detail = await _detail(harness, practice, note_id)
    assert (detail["analysis"]["outdated"], detail["analysis"]["payer_changed"]) == (True, False)
    again = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)
    assert again.json() == {"status": "queued"}
    await read_next_note(harness, icd_catalog)

    detail = await _detail(harness, practice, note_id)
    assert [row["reason"] for row in detail["history"]["analyses"]] == ["upload", "prompt"]
    assert detail["analysis"]["outdated"] is False


async def test_a_note_read_with_the_live_prompt_is_not_read_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _read_with(note_id, PROMPT_VERSION)

    refused = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)

    assert (await _detail(harness, practice, note_id))["analysis"]["outdated"] is False
    assert (refused.status_code, refused.json()["message"]) == (409, PAYER_UNCHANGED)
