from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Conflict, Forbidden
from app.core.roles import ASKERS, COMPLIANCE
from app.models import AddendumRequest, Note
from app.services.audit_log import record_access
from app.services.compliance_clearance import ASKED_BY_COMPLIANCE, clear_note
from app.services.note_change_history import record_note_change
from app.services.request_askers import asker_of

__all__ = [
    "ASKED_BY_COMPLIANCE",
    "FLAGGER_REFUSED",
    "WAITING_FOR_COMPLIANCE",
    "NOT_YOUR_REQUEST",
    "clear_for_provider",
    "refuse_query_sender",
    "refuse_request_manager",
]

COMPLIANCE_LANE = "compliance"
WAITING_FOR_COMPLIANCE = "this note is waiting for compliance"
FLAGGER_REFUSED = "a note can't be cleared by the person who flagged it"
ROLE_REFUSED = "your role cannot do this"
NOT_YOUR_REQUEST = "compliance reminds or cancels only the requests it sent"


def refuse_query_sender(actor: Actor, note: Note) -> None:
    if note.lane != COMPLIANCE_LANE:
        if actor.role not in ASKERS:
            raise Forbidden(ROLE_REFUSED)
        return
    if actor.role not in COMPLIANCE:
        raise Conflict(WAITING_FOR_COMPLIANCE)
    if note.flagged_by == actor.user.id:
        raise Forbidden(FLAGGER_REFUSED)


async def refuse_request_manager(db: AsyncSession, actor: Actor, request: AddendumRequest) -> None:
    if actor.role in ASKERS:
        return
    if actor.role not in COMPLIANCE:
        raise Forbidden(ROLE_REFUSED)
    if await asker_of(db, request) != actor.user.id:
        raise Forbidden(NOT_YOUR_REQUEST)


def clear_for_provider(db: AsyncSession, actor: Actor, note: Note) -> None:
    if note.lane != COMPLIANCE_LANE:
        return
    if note.flag_reason is not None:
        record_note_change(db, actor, note, "flag", old=note.flag_reason, new=None, reason=ASKED_BY_COMPLIANCE)
    note.flag_reason = None
    clear_note(note, actor.user.id)
    record_access(db, actor, "compliance ask", note_id=note.id, detail=ASKED_BY_COMPLIANCE)
