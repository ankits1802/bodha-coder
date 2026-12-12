from datetime import date

from sqlalchemy import delete, func, select, update

from app.core.db import SessionFactory
from app.models import Note, NoteText, Passage, PassageNote, utcnow
from app.schedule import index_missing_passages_once
from app.services.code_sets import next_revision
from app.services.passage_backfill import backfill_note, unindexed_notes
from tests.api.review_helpers import read_note_for
from tests.builders import patient_named, practice_with_provider, reviewed_note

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


async def test_one_pass_keeps_indexing_while_each_batch_comes_back_full(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    names = [f"2026-11-2{day} - {patient_named(day)} - 99215 - Progress.pdf" for day in (3, 4, 5)]
    note_ids = [await read_note_for(harness, icd_catalog, practice, name) for name in names]
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id.in_(note_ids)).values(service_date=utcnow().date()))
        await db.execute(delete(PassageNote).where(PassageNote.note_id.in_(note_ids)))
        await db.commit()

    assert await index_missing_passages_once(batch=2, seconds=60) == 3

    async with SessionFactory() as db:
        assert await unindexed_notes(db, since=SINCE, limit=10) == []
