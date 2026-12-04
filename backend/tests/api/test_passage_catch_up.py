from datetime import date

from sqlalchemy import delete, func, select

from app.core.db import SessionFactory
from app.models import NoteText, Passage, PassageNote
from app.services.code_sets import next_revision
from app.services.passage_backfill import backfill_note, unindexed_notes
from tests.builders import reviewed_note

SINCE = date(2026, 1, 1)


async def test_a_read_note_without_passages_is_found_and_indexed_once(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    async with SessionFactory() as db:
        assert await unindexed_notes(db, since=SINCE, limit=10) == []
        await db.execute(delete(PassageNote).where(PassageNote.note_id == note_id))
        await db.commit()
        assert await unindexed_notes(db, since=SINCE, limit=10) == [note_id]

    async with SessionFactory() as db:
        assert await backfill_note(db, note_id) is True

    async with SessionFactory() as db:
        assert await unindexed_notes(db, since=SINCE, limit=10) == []
        assert await unindexed_notes(db, since=date(2099, 1, 1), limit=10) == []


async def test_a_document_without_text_replaces_the_old_passages_and_is_not_picked_again(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    async with SessionFactory() as db:
        revision = await next_revision(db, NoteText, note_id)
        db.add(NoteText(note_id=note_id, revision=revision, source="document", text=""))
        await db.commit()
    async with SessionFactory() as db:
        assert await backfill_note(db, note_id) is True

    async with SessionFactory() as db:
        row = await db.scalar(select(PassageNote).where(PassageNote.note_id == note_id))
        assert row.text_revision == revision
        assert await db.scalar(select(func.count()).select_from(Passage).where(Passage.note_ref == row.id)) == 0
        await db.execute(delete(PassageNote).where(PassageNote.note_id == note_id))
        await db.commit()
        assert await unindexed_notes(db, since=SINCE, limit=10) == [note_id]
    async with SessionFactory() as db:
        await backfill_note(db, note_id)
    async with SessionFactory() as db:
        assert await unindexed_notes(db, since=SINCE, limit=10) == []
