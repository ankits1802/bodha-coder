from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.object_store import ObjectStore, note_document_revision_key, word_original_key
from app.adapters.pdf_text import DocumentUnreadable
from app.core.deadlines import Deadline
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import VOIDED, AddendumRequest, Analysis, Note, NoteText
from app.services.analysis import next_revision, request_analysis
from app.services.audit_log import record_access
from app.services.billed_from_note import withdraw_note_fill
from app.services.compliance_clearance import end_clearance
from app.services.file_reads import FieldReader, SentFile
from app.services.held_files import holder_of, unless_held
from app.services.note_files import DOCX_TYPE, PDF_TYPE, REQUEST_READING_SECONDS, NoteFile, read_note_file
from app.services.note_source import layer_text_to_store
from app.services.several_notes import reads_as_several

__all__ = ["HELD_ELSEWHERE", "NewDocument", "replace_document"]

FIXED_DOCUMENT_STATUSES = ("exported", "reading", VOIDED)
SEVERAL_FOR_ONE = "holds several notes; add it on Upload notes to split it"
HELD_ELSEWHERE = "this PDF is already uploaded as another note"


@dataclass(frozen=True)
class NewDocument:
    name: str
    data: bytes


async def replace_document(
    db: AsyncSession,
    store: ObjectStore,
    actor: Actor,
    note_id: str,
    document: NewDocument,
    *,
    fields: FieldReader | None = None,
) -> Note:
    await _check_replaceable(db, await _locked_note(db, actor, note_id))
    until = Deadline.after(REQUEST_READING_SECONDS)
    received = await read_note_file(document.name, document.data, until=until)
    sha256 = hashlib.sha256(received.pdf).hexdigest()
    if await reads_as_several(db, fields, actor.own_practice, SentFile(document.name, sha256, received.pdf)):
        raise Invalid(f"{document.name} {SEVERAL_FOR_ONE}")
    note = await _locked_note(db, actor, note_id)
    await _check_replaceable(db, note)
    text = await _document_text(document.name, received.pdf, until)
    await _check_new_file(db, note, sha256)
    revision = await next_revision(db, NoteText, note.id)
    key = note_document_revision_key(note.practice_id, note.id, revision)

    async def take_file() -> None:
        note.file_key, note.file_name, note.file_sha256 = key, document.name[:255], sha256

    if not await unless_held(db, take_file):
        raise Conflict(HELD_ELSEWHERE)
    await _store(store, key, received)
    db.add(NoteText(note_id=note.id, revision=revision, source="document", text=text))
    await withdraw_note_fill(db, note.id)
    end_clearance(note)
    note.file_bytes, note.status, note.approved_by, note.approved_at = len(received.pdf), "queued", None, None
    await db.execute(
        update(Analysis).where(Analysis.note_id == note.id, Analysis.status == "queued").values(status="superseded")
    )
    await request_analysis(db, note, reason="document")
    record_access(db, actor, "replaced PDF", note_id=note.id, detail=f"document revision {revision}")
    await db.commit()
    return note


async def _locked_note(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await db.scalar(
        select(Note)
        .where(Note.id == note_id, Note.practice_id == actor.practice_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if note is None:
        raise NotFound("note not found")
    return note


async def _check_replaceable(db: AsyncSession, note: Note) -> None:
    if note.status in FIXED_DOCUMENT_STATUSES:
        raise Conflict("the PDF of an exported, voided or being-read note cannot be replaced")
    open_request = await db.scalar(
        select(AddendumRequest.id).where(AddendumRequest.note_id == note.id, AddendumRequest.status == "sent")
    )
    if open_request is not None:
        raise Conflict("cancel the open provider request before replacing the PDF")


async def _store(store: ObjectStore, key: str, received: NoteFile) -> None:
    await store.put(key, received.pdf, content_type=PDF_TYPE)
    if received.original is not None:
        await store.put(word_original_key(key), received.original, content_type=DOCX_TYPE)


async def _document_text(name: str, pdf: bytes, until: Deadline) -> str:
    try:
        layer = await documents.pdf_layer(pdf, until=until)
    except DocumentUnreadable as error:
        raise Invalid(f"{name}: {error}") from error
    return layer_text_to_store(layer)


async def _check_new_file(db: AsyncSession, note: Note, sha256: str) -> None:
    holder = await holder_of(db, note.practice_id, sha256, project_id=note.project_id)
    if holder == note.id:
        raise Conflict("this PDF is already the note's document")
    if holder is not None:
        raise Conflict(HELD_ELSEWHERE)
