from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.notes import Note
from tests.builders import practice_with_provider, read_next_note, upload_note


async def test_a_note_being_read_tells_its_state_without_counting_as_opened(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    upload = await upload_note(harness, practice)
    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.batch_id == upload.json()["batch_id"]))

    queued = await harness.client.get(f"/api/notes/{note.id}/state", headers=practice.admin)
    assert queued.json() == {"status": "queued"}

    await read_next_note(harness, icd_catalog)
    read = await harness.client.get(f"/api/notes/{note.id}/state", headers=practice.admin)
    assert read.json() == {"status": "ready"}

    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    assert "opened note" not in [entry["action"] for entry in log]


async def test_another_practice_cannot_ask_a_note_state(harness):
    practice = await practice_with_provider(harness)
    upload = await upload_note(harness, practice)
    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.batch_id == upload.json()["batch_id"]))
    other = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")

    refused = await harness.client.get(f"/api/notes/{note.id}/state", headers=other.admin)
    assert refused.status_code == 404
