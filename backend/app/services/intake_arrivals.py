from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_listing import ListingStore
from app.ai.file_fields import FieldLists
from app.core.config import BACKGROUND_MODEL_SECONDS
from app.core.deadlines import Deadline
from app.core.errors import Invalid
from app.models import Practice
from app.services.file_reads import FieldReader, FileToRead, read_files
from app.services.intake_inbox import arrival_keys, arrival_name, is_arrival_name, move_out_of_inbox, sort_inbox
from app.services.intake_settings import IntakeConfig
from app.services.note_files import NOTE_SUFFIXES, page_texts
from app.services.practice_directory import practice_lists
from app.services.scanned_text import PageScanner, page_scanner, with_scanned_text
from app.services.uploads import UploadFile, file_digest, file_problem, received_file

__all__ = ["INTAKE_BATCH", "Arrivals", "intake_batches", "named_arrivals", "readable_upload"]

INTAKE_BATCH = 25


@dataclass(frozen=True)
class Arrivals:
    inbox: str
    config: IntakeConfig
    day: date


@dataclass(frozen=True)
class _Arrival:
    key: str
    data: bytes


@dataclass(frozen=True)
class _Reading:
    fields: FieldReader
    practice: Practice
    lists: FieldLists
    deadline: Deadline


def intake_batches[Item](items: Sequence[Item]) -> list[Sequence[Item]]:
    return [items[start : start + INTAKE_BATCH] for start in range(0, len(items), INTAKE_BATCH)]


async def named_arrivals(
    db: AsyncSession, store: ListingStore, practice: Practice, found: Arrivals, *, fields: FieldReader | None
) -> list[str]:
    keys = await arrival_keys(store, found.inbox)
    named = [key for key in keys if is_arrival_name(key)]
    fresh = [key for key in keys if not is_arrival_name(key)]
    placed = {key for group in sort_inbox(found.inbox, fresh, found.config, found.day).groups for key in group.keys}
    reading = None if fields is None or not fresh else await _reading(db, fields, practice)
    for keys_in_batch in intake_batches(fresh):
        if reading is not None and reading.deadline.passed:
            break
        batch = [_Arrival(key, await store.get(key)) for key in keys_in_batch]
        unread, read_any = await _unread(db, reading, [item for item in batch if item.key in placed])
        named += [await _rename(store, found.inbox, item) for item in batch if item.key not in unread]
        if not read_any:
            break
    return sorted(set(named))


async def readable_upload(sent: UploadFile) -> tuple[UploadFile, str | None]:
    try:
        file = await received_file(sent)
    except Invalid as error:
        return sent, error.message
    return file, file_problem(file)


async def _reading(db: AsyncSession, fields: FieldReader, practice: Practice) -> _Reading:
    lists = await practice_lists(db, practice)
    return _Reading(fields, practice, lists, Deadline.after(BACKGROUND_MODEL_SECONDS))


async def _unread(
    db: AsyncSession, reading: _Reading | None, placed: Sequence[_Arrival]
) -> tuple[frozenset[str], bool]:
    if reading is None:
        return frozenset(), True
    scanner = page_scanner(reading.fields.pages)
    wanted = [(item.key, found) for item in placed if (found := await _file_to_read(item, scanner)) is not None]
    if not wanted:
        return frozenset(), True
    sent = [found for _, found in wanted]
    outcomes = await read_files(db, reading.fields, reading.practice.id, sent, reading.lists, deadline=reading.deadline)
    await db.commit()
    unread = frozenset(key for (key, _), outcome in zip(wanted, outcomes, strict=True) if not outcome.settled)
    return unread, len(unread) < len(wanted)


async def _file_to_read(item: _Arrival, scanner: PageScanner | None) -> FileToRead | None:
    name = PurePosixPath(item.key).name
    if not name.lower().endswith(NOTE_SUFFIXES):
        return None
    file, problem = await readable_upload(UploadFile(name, item.data, None, None))
    if problem is not None:
        return None
    pages = await with_scanned_text(file.data, await page_texts(file.data), scanner)
    return FileToRead(name, file_digest(file), pages)


async def _rename(store: ListingStore, inbox: str, item: _Arrival) -> str:
    path = PurePosixPath(item.key)
    target = f"{path.parent}/{arrival_name(path.name, item.data)}"
    await move_out_of_inbox(store, inbox, item.key, target, item.data)
    return target
