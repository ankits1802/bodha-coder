from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.models import VOIDED, ChartUsage, Note, SourceFile, SourceNote, SourcePart, SourceSplit, User

__all__ = [
    "SPLIT_AGAIN",
    "NoteSource",
    "charged_already",
    "note_source",
    "return_to_split",
    "split_record",
    "take_back_from_split",
    "uncharged_notes",
]

MADE = "note"
SPLIT_AGAIN = "the file this note came from was split again; use the notes of the newer split"


@dataclass(frozen=True)
class NoteSource:
    source: SourceFile
    split: SourceSplit
    part: SourcePart

    @property
    def is_whole(self) -> bool:
        return len(self.part.pages) == self.source.pages


async def note_source(db: AsyncSession, note_id: str) -> NoteSource | None:
    query = (
        select(SourceFile, SourceSplit, SourcePart)
        .join(SourceSplit, SourceSplit.source_id == SourceFile.id)
        .join(SourcePart, SourcePart.split_id == SourceSplit.id)
        .join(SourceNote, SourceNote.part_id == SourcePart.id)
        .where(SourceNote.note_id == note_id, SourceNote.outcome == MADE)
    )
    found = (await db.execute(query.limit(1))).first()
    return NoteSource(*found) if found else None


async def return_to_split(db: AsyncSession, notes: Sequence[Note]) -> None:
    await db.flush()
    split_from = (
        select(SourceSplit.source_id)
        .join(SourcePart, SourcePart.split_id == SourceSplit.id)
        .join(SourceNote, SourceNote.part_id == SourcePart.id)
        .where(SourceNote.note_id.in_([note.id for note in notes]), SourceNote.outcome == MADE)
    )
    query = select(SourceFile).where(SourceFile.id.in_(split_from), SourceFile.state == "split")
    query = query.order_by(SourceFile.id).with_for_update().execution_options(populate_existing=True)
    for source in (await db.scalars(query)).all():
        if not await _standing_notes(db, source.id):
            source.state = "waiting"


async def take_back_from_split(db: AsyncSession, note: Note) -> None:
    found = await note_source(db, note.id)
    if found is None:
        return
    source = await db.get_one(SourceFile, found.source.id, with_for_update=True, populate_existing=True)
    latest = await db.scalar(select(func.max(SourceSplit.revision)).where(SourceSplit.source_id == source.id))
    if found.split.revision != latest:
        raise Conflict(SPLIT_AGAIN)
    if source.state == "waiting":
        source.state = "split"


async def charged_already(db: AsyncSession, note_id: str) -> bool:
    found = await note_source(db, note_id)
    if found is None:
        return False
    source = await db.get_one(SourceFile, found.source.id, with_for_update=True, populate_existing=True)
    made = (
        select(SourceSplit.id.label("split_id"), SourceNote.note_id)
        .join(SourcePart, SourcePart.split_id == SourceSplit.id)
        .join(SourceNote, SourceNote.part_id == SourcePart.id)
        .where(SourceSplit.source_id == source.id, SourceNote.outcome == MADE)
        .subquery()
    )
    sizes = select(func.count().label("notes")).select_from(made).group_by(made.c.split_id).subquery()
    most = await db.scalar(select(func.max(sizes.c.notes)))
    charged = await db.scalar(select(func.count(ChartUsage.id)).where(ChartUsage.note_id.in_(select(made.c.note_id))))
    return (charged or 0) >= (most or 0)


def uncharged_notes() -> Select[tuple[str | None]]:
    placed = (
        select(SourceSplit.source_id, SourceSplit.revision, SourceNote.note_id)
        .join(SourcePart, SourcePart.split_id == SourceSplit.id)
        .join(SourceNote, SourceNote.part_id == SourcePart.id)
        .where(SourceNote.outcome == MADE)
        .subquery()
    )
    charged = select(placed.c.source_id).join(ChartUsage, ChartUsage.note_id == placed.c.note_id)
    return select(placed.c.note_id).where(
        placed.c.revision > 1,
        placed.c.source_id.in_(charged),
        placed.c.note_id.not_in(select(ChartUsage.note_id)),
    )


async def split_record(db: AsyncSession, note_id: str) -> dict[str, Any] | None:
    found = await note_source(db, note_id)
    if found is None:
        return None
    by = await db.scalar(select(User.name).where(User.id == found.split.actor_id)) if found.split.actor_id else None
    return {
        "original_sha256": found.source.sha256,
        "original_bytes": found.source.size_bytes,
        "original_pages": found.source.pages,
        "received_at": found.source.created_at.isoformat(),
        "channel": found.source.channel,
        "note_pages": found.part.pages,
        "note_file_sha256": found.part.sha256,
        "split_revision": found.split.revision,
        "confirmed_by": by,
        "confirmed_at": found.split.created_at.isoformat(),
    }


async def _standing_notes(db: AsyncSession, source_id: str) -> int:
    query = (
        select(func.count(Note.id))
        .join(SourceNote, SourceNote.note_id == Note.id)
        .join(SourcePart, SourcePart.id == SourceNote.part_id)
        .join(SourceSplit, SourceSplit.id == SourcePart.split_id)
        .where(SourceSplit.source_id == source_id, SourceNote.outcome == MADE, Note.status != VOIDED)
    )
    return await db.scalar(query) or 0
