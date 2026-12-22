from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import AddendumRequest, Note
from app.services.analysis import request_analysis
from app.services.audit_log import record_access
from app.services.compliance_queries import refuse_request_manager
from app.services.level_followups import cancel_open_request
from app.services.note_change_history import record_note_change
from app.services.note_voids import refuse_voided
from app.services.payers import listed_payer
from app.services.reminders import NO_OPEN_REQUEST, open_request_of
from app.services.review_actions import note_for

EDITABLE = ("queued", "ready", "failed")


async def change_visit_type(db: AsyncSession, actor: Actor, note_id: str, visit_type: str) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    if note.status not in EDITABLE:
        raise Conflict("reopen the note before changing its visit type")
    if note.visit_type == visit_type:
        return note
    previous, note.visit_type = note.visit_type, visit_type
    if note.status != "queued":
        note.status = "queued"
        await request_analysis(db, note, reason="visit_type")
    record_note_change(db, actor, note, "visit_type", old=previous, new=visit_type)
    record_access(db, actor, "changed visit type", note_id=note.id, detail=f"{previous} to {visit_type}")
    await db.commit()
    return note


async def cancel_request(db: AsyncSession, actor: Actor, note_id: str, request_id: str | None = None) -> Note:
    note = await note_for(db, actor, note_id)
    request = await open_request_of(db, note, request_id)
    request = await db.get_one(AddendumRequest, request.id, with_for_update=True, populate_existing=True)
    if request.status != "sent":
        raise NotFound(NO_OPEN_REQUEST)
    note = await note_for(db, actor, note_id, locked=True)
    await refuse_request_manager(db, actor, request)
    await cancel_open_request(db, request)
    record_access(db, actor, "cancelled provider request", note_id=note.id)
    await db.commit()
    return note


async def set_payer(db: AsyncSession, actor: Actor, note_id: str, payer_id: str | None) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    refuse_voided(note)
    if note.status == "exported":
        raise Conflict("an exported note keeps its payor")
    if payer_id is not None and listed_payer(actor.practice, payer_id) is None:
        raise NotFound("payor not found")
    if note.payer != payer_id:
        record_note_change(db, actor, note, "payer", old=note.payer, new=payer_id)
    note.payer = payer_id
    record_access(db, actor, "set payer", note_id=note.id)
    await db.commit()
    return note
