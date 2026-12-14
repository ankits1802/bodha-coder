from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.em import is_em_code
from app.codes.note_codes import visit_code_in_note
from app.models import CodeSet, Note
from app.services.code_sets import FILLED_FROM_NOTE, codes_edited, next_revision
from app.services.passage_index import document_text
from app.services.visit_types import follow_billed_codes

__all__ = [
    "NOTE_REASON",
    "BilledSource",
    "NoteBilling",
    "billed_source",
    "billed_with_note_code",
    "code_waiting_in_note",
    "with_note_visit_code",
]

BilledSource = Literal["upload", "note", "none"]
BILLED = "billed"
NOTE_REASON = FILLED_FROM_NOTE


@dataclass(frozen=True)
class NoteBilling:
    codes: tuple[Code, ...]
    retyped: bool = False


def with_note_visit_code(billed: tuple[Code, ...], text: str | None) -> tuple[Code, ...]:
    if text is None or _has_visit_code(billed):
        return billed
    found = visit_code_in_note(text)
    return billed if found is None else (found, *billed)


async def billed_with_note_code(
    db: AsyncSession, note: Note, billed: tuple[Code, ...], text: str | None
) -> NoteBilling:
    filled = with_note_visit_code(billed, text)
    if filled == billed or await codes_edited(db, note.id, BILLED):
        return NoteBilling(billed)
    db.add(
        CodeSet(
            note_id=note.id,
            kind=BILLED,
            revision=await next_revision(db, CodeSet, note.id, kind=BILLED),
            codes=[code.as_json() for code in filled],
            reason=NOTE_REASON,
            actor_id=None,
        )
    )
    return NoteBilling(filled, await follow_billed_codes(db, note, filled))


async def billed_source(db: AsyncSession, note_id: str) -> BilledSource:
    latest = await db.scalar(
        select(CodeSet)
        .where(CodeSet.note_id == note_id, CodeSet.kind == BILLED)
        .order_by(CodeSet.revision.desc())
        .limit(1)
    )
    if latest is None or not _has_visit_code(Code.from_json(item) for item in latest.codes):
        return "none"
    return "note" if latest.reason == NOTE_REASON else "upload"


async def code_waiting_in_note(db: AsyncSession, note_id: str) -> bool:
    if await billed_source(db, note_id) != "none" or await codes_edited(db, note_id, BILLED):
        return False
    text = await document_text(db, note_id)
    return text is not None and visit_code_in_note(text.text) is not None


def _has_visit_code(codes: Iterable[Code]) -> bool:
    return any(code.type == "CPT" and is_em_code(code.code) for code in codes)
