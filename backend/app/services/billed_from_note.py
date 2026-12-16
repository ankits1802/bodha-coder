from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.em import is_em_code
from app.models import CodeSet, Note
from app.services.code_sets import (
    DOCUMENT_REPLACED,
    EDITED_BY_PERSON,
    FILLED_FROM_NOTE,
    codes_edited,
    latest_codes,
    next_revision,
)
from app.services.file_reads import stated_answer
from app.services.upload_matching import note_visit_code
from app.services.visit_types import follow_billed_codes

__all__ = [
    "NOTE_REASON",
    "BilledSource",
    "NoteBilling",
    "billed_source",
    "billed_with_note_code",
    "code_waiting_in_note",
    "visit_code_from_note",
    "visit_code_source",
    "with_note_visit_code",
    "withdraw_note_fill",
]

BilledSource = Literal["upload", "note", "edited", "none"]
BILLED = "billed"
NOTE_REASON = FILLED_FROM_NOTE


@dataclass(frozen=True)
class NoteBilling:
    codes: tuple[Code, ...]
    retyped: bool = False


def with_note_visit_code(billed: tuple[Code, ...], stated: Code | None) -> tuple[Code, ...]:
    return billed if billed or stated is None else (stated,)


async def billed_with_note_code(
    db: AsyncSession, note: Note, billed: tuple[Code, ...], stated: Code | None
) -> NoteBilling:
    filled = with_note_visit_code(billed, stated)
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


async def withdraw_note_fill(db: AsyncSession, note_id: str) -> None:
    query = select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == BILLED)
    rows = list((await db.scalars(query.order_by(CodeSet.revision.desc()).limit(2))).all())
    if not rows or rows[0].reason != NOTE_REASON:
        return
    filled, before = rows
    db.add(
        CodeSet(
            note_id=note_id,
            kind=BILLED,
            revision=filled.revision + 1,
            codes=list(before.codes),
            reason=DOCUMENT_REPLACED,
            actor_id=None,
        )
    )


async def billed_source(db: AsyncSession, note_id: str) -> BilledSource:
    query = select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == BILLED).order_by(CodeSet.revision)
    return visit_code_source(list((await db.scalars(query)).all()))


async def visit_code_from_note(db: AsyncSession, note_id: str) -> bool:
    return await billed_source(db, note_id) == "note"


def visit_code_source(rows: Sequence[CodeSet]) -> BilledSource:
    visit = _visit_code(rows[-1].codes) if rows else None
    if visit is None:
        return "none"
    origin = rows[-1]
    for row in reversed(rows[:-1]):
        if _visit_code(row.codes) != visit:
            break
        origin = row
    if origin.reason == NOTE_REASON:
        return "note"
    return "edited" if origin.reason == EDITED_BY_PERSON else "upload"


async def code_waiting_in_note(db: AsyncSession, note: Note) -> bool:
    if await codes_edited(db, note.id, BILLED):
        return False
    billed = await latest_codes(db, note.id, BILLED)
    stated = note_visit_code(await stated_answer(db, note.practice_id, note.file_sha256))
    return with_note_visit_code(billed, stated) != billed


def _visit_code(codes: Iterable[dict[str, Any]]) -> str | None:
    return next((code.code for code in map(Code.from_json, codes) if _is_visit_code(code)), None)


def _is_visit_code(code: Code) -> bool:
    return code.type == "CPT" and is_em_code(code.code)
