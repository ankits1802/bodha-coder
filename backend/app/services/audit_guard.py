from __future__ import annotations

from sqlalchemy import ColumnElement, exists
from sqlalchemy.orm import aliased

from app.core.errors import Conflict
from app.models import AddendumRequest, Note

__all__ = [
    "AUDIT_NOTE_REFUSAL",
    "in_scope",
    "is_audit_note",
    "outside_audits",
    "refuse_audit_note",
    "requests_outside_audits",
]

AUDIT_NOTE_REFUSAL = "this note belongs to a bulk audit: it is read and reported, never sent to the provider or billed"
AUDITED = aliased(Note, name="audited_note")


def is_audit_note(note: Note) -> bool:
    return note.project_id is not None


def refuse_audit_note(note: Note) -> None:
    if is_audit_note(note):
        raise Conflict(AUDIT_NOTE_REFUSAL)


def outside_audits() -> ColumnElement[bool]:
    return Note.project_id.is_(None)


def in_scope(project_id: str | None) -> ColumnElement[bool]:
    return Note.project_id.is_(None) if project_id is None else Note.project_id == project_id


def requests_outside_audits() -> ColumnElement[bool]:
    audited = exists().where(AUDITED.id == AddendumRequest.note_id, AUDITED.project_id.is_not(None))
    return ~audited.correlate(AddendumRequest)
