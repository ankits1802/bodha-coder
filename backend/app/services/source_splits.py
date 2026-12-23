from __future__ import annotations

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.object_store import ObjectStore, source_file_key, source_note_key
from app.adapters.pdf_text import DocumentUnreadable
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, Unavailable
from app.core.plurals import counted
from app.models import VOIDED, Note, SourceFile, SourceNote, SourcePart, SourceSplit
from app.models.source_files import ERROR_LENGTH
from app.services.audit_log import record_access
from app.services.note_files import PDF_TYPE
from app.services.source_files import source_for

__all__ = [
    "MAX_SOURCE_NOTES",
    "confirm_split",
    "current_split",
    "keep_whole",
    "make_next_split",
    "split_parts",
]

MAX_SOURCE_NOTES = 100
SPLITTABLE = ("waiting", "placing", "failed")
NOT_WAITING = "this file is not waiting to be split"
NOT_SPLIT = "this file could not be split"
CHANGED = "someone else changed this split; open it again"
NOTES_MADE = "notes were already made from this file"

logger = logging.getLogger("bodha.sources")


@dataclass(frozen=True)
class MadeFile:
    position: int
    pages: tuple[int, ...]
    key: str
    sha256: str


async def current_split(db: AsyncSession, source_id: str) -> SourceSplit | None:
    query = select(SourceSplit).where(SourceSplit.source_id == source_id).order_by(SourceSplit.revision.desc())
    return await db.scalar(query.limit(1))


async def split_parts(db: AsyncSession, split_id: str) -> list[SourcePart]:
    query = select(SourcePart).where(SourcePart.split_id == split_id).order_by(SourcePart.position)
    return list((await db.scalars(query)).all())


async def confirm_split(
    db: AsyncSession, actor: Actor, source_id: str, notes: Sequence[Sequence[int]], *, revision: int
) -> SourceFile:
    source = await source_for(db, actor, source_id, locked=True)
    if source.state not in SPLITTABLE:
        raise Conflict(NOT_WAITING)
    chosen = _checked_notes(notes, source.pages)
    await _next_split(db, actor, source, chosen, reason="person", revision=revision)
    source.state, source.error = "splitting", None
    record_access(db, actor, "split a file", detail=f"{counted(len(chosen), 'note')}, file {source.id}")
    await db.commit()
    return source


async def keep_whole(db: AsyncSession, actor: Actor, source_id: str, *, revision: int) -> SourceFile:
    source = await source_for(db, actor, source_id, locked=True)
    if source.state not in SPLITTABLE:
        raise Conflict(NOT_WAITING)
    await _next_split(db, actor, source, [_every_page(source)], reason="whole", revision=revision)
    source.state, source.error = "splitting", None
    record_access(db, actor, "kept a file as one note", detail=f"file {source.id}")
    await db.commit()
    return source


def _every_page(source: SourceFile) -> list[int]:
    return list(range(1, source.pages + 1))


def _checked_notes(notes: Sequence[Sequence[int]], count: int) -> list[list[int]]:
    if not 1 <= len(notes) <= MAX_SOURCE_NOTES:
        raise Invalid(f"a file is split into 1 to {MAX_SOURCE_NOTES} notes")
    chosen = [sorted(pages) for pages in notes]
    used = [page for pages in chosen for page in pages]
    if not all(chosen) or len(set(used)) != len(used) or min(used) < 1 or max(used) > count:
        raise Invalid("each page belongs to one note at most, and each note has at least one page")
    return sorted(chosen)


async def _next_split(
    db: AsyncSession, actor: Actor, source: SourceFile, notes: list[list[int]], *, reason: str, revision: int
) -> None:
    latest = await current_split(db, source.id)
    held = latest.revision if latest else 0
    if held != revision:
        raise Conflict(CHANGED)
    if latest is not None and (await _notes_made(db, latest.id) or await _notes_arriving(db, source, latest)):
        raise Conflict(NOTES_MADE)
    db.add(
        SourceSplit(
            practice_id=source.practice_id,
            source_id=source.id,
            revision=held + 1,
            reason=reason,
            notes=notes,
            actor_id=actor.user.id,
        )
    )


async def _notes_made(db: AsyncSession, split_id: str) -> bool:
    query = select(func.count(SourceNote.id)).join(SourcePart, SourcePart.id == SourceNote.part_id)
    query = query.join(Note, Note.id == SourceNote.note_id).where(SourceNote.outcome == "note", Note.status != VOIDED)
    return bool(await db.scalar(query.where(SourcePart.split_id == split_id)))


async def _notes_arriving(db: AsyncSession, source: SourceFile, split: SourceSplit) -> bool:
    made = select(SourcePart.sha256).where(SourcePart.split_id == split.id, SourcePart.sha256.is_not(None))
    query = select(Note.id).where(
        Note.practice_id == source.practice_id,
        Note.project_id.is_not_distinct_from(source.project_id),
        Note.file_sha256.in_(made),
        Note.created_at > split.created_at,
        Note.status != VOIDED,
    )
    return await db.scalar(query.limit(1)) is not None


async def make_next_split(db: AsyncSession, store: ObjectStore) -> bool:
    source = await db.scalar(
        select(SourceFile)
        .where(SourceFile.state == "splitting")
        .order_by(SourceFile.created_at, SourceFile.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if source is None:
        await db.rollback()
        return False
    split = await current_split(db, source.id)
    if split is None:
        raise RuntimeError(f"file {source.id} is splitting without a split")
    try:
        made = await _made_files(store, source, split)
    except (DocumentUnreadable, ValueError) as error:
        return await _could_not_split(db, source, error, str(error))
    except (OSError, Unavailable):
        raise
    except Exception as error:
        return await _could_not_split(db, source, error, NOT_SPLIT)
    db.add_all(_parts(source, split, made))
    source.state = "placing"
    await db.commit()
    return True


async def _could_not_split(db: AsyncSession, source: SourceFile, error: Exception, reason: str) -> bool:
    logger.error("file %s could not be split (%s)", source.id, type(error).__name__)
    source.state, source.error = "failed", reason[:ERROR_LENGTH]
    await db.commit()
    return True


async def _made_files(store: ObjectStore, source: SourceFile, split: SourceSplit) -> list[MadeFile]:
    original_key = source_file_key(source.practice_id, source.id)
    if split.notes == [_every_page(source)]:
        return [MadeFile(1, tuple(split.notes[0]), original_key, source.sha256)]
    original, made = await store.get(original_key), []
    for position, pages in enumerate(split.notes, start=1):
        data = await documents.split_pdf(original, pages)
        key = source_note_key(source.practice_id, source.id, split.revision, position)
        await store.put(key, data, content_type=PDF_TYPE)
        made.append(MadeFile(position, tuple(pages), key, hashlib.sha256(data).hexdigest()))
    return made


def _parts(source: SourceFile, split: SourceSplit, made: Sequence[MadeFile]) -> list[SourcePart]:
    def part(position: int, kind: str, pages: Sequence[int]) -> SourcePart:
        return SourcePart(
            practice_id=source.practice_id, split_id=split.id, position=position, kind=kind, pages=list(pages)
        )

    parts = []
    for file in made:
        found = part(file.position, "note", file.pages)
        found.file_key, found.sha256 = file.key, file.sha256
        parts.append(found)
    used = {page for file in made for page in file.pages}
    left = [page for page in range(1, source.pages + 1) if page not in used]
    return [*parts, part(len(made) + 1, "left_out", left)] if left else parts
