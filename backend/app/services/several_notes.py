from __future__ import annotations

from collections.abc import Collection, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS
from app.ai.file_fields import FILE_TEXT_LIMIT, ONE_NOTE, SEVERAL_NOTES, UNSURE_NOTES, FileFieldsAnswer
from app.core.config import BACKGROUND_MODEL_SECONDS
from app.core.deadlines import Deadline
from app.core.errors import Invalid, Unavailable
from app.models import Practice, SourcePart
from app.services.file_reads import (
    FieldReader,
    FileReading,
    FileToRead,
    SentFile,
    kept_answers,
    read_files,
    read_unread,
)
from app.services.note_files import page_texts
from app.services.practice_directory import practice_lists
from app.services.scanned_text import page_scanner, pages_to_scan, with_scanned_text

__all__ = [
    "holds_several",
    "is_one_note",
    "names_several",
    "needs_split",
    "read_single_notes",
    "read_whole",
    "refuse_several",
    "settled_digests",
    "waits_for_a_person",
    "waits_to_be_split",
]

SPLIT_FIRST = "holds several notes; split it or keep it as one note"
SEVERAL_FOR_ONE = "holds several notes; add it on Upload notes to split it"
NOT_CHECKED = "could not be checked for several notes; try again"


def read_whole(texts: Sequence[str]) -> bool:
    short = {number for number, text in enumerate(texts, start=1) if len(text.strip()) < MIN_TEXT_LAYER_CHARS}
    return short <= set(pages_to_scan(texts)) and sum(len(text) for text in texts) <= FILE_TEXT_LIMIT


def names_several(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    if answer is None:
        return False
    if answer.notes == SEVERAL_NOTES:
        return True
    return answer.notes == UNSURE_NOTES and any(text.strip() for text in texts)


def needs_split(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    return names_several(answer, texts) or not read_whole(texts)


def waits_for_a_person(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    return needs_split(answer, texts) or _unanswered(answer, texts)


def _unanswered(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    return len(texts) > 1 and (answer is None or answer.notes != ONE_NOTE)


async def settled_digests(db: AsyncSession, practice_id: str, digests: Collection[str]) -> set[str]:
    if not digests:
        return set()
    wanted = sorted(digests)
    parts = await db.scalars(
        select(SourcePart.sha256).where(SourcePart.practice_id == practice_id, SourcePart.sha256.in_(wanted))
    )
    return {digest for digest in parts.all() if digest}


async def holds_several(db: AsyncSession, practice_id: str, sha256: str) -> bool:
    if SEVERAL_NOTES not in await _stated(db, practice_id, sha256):
        return False
    return not await _settled(db, practice_id, sha256)


async def is_one_note(db: AsyncSession, practice_id: str, sha256: str) -> bool:
    stated = await _stated(db, practice_id, sha256)
    if ONE_NOTE in stated and SEVERAL_NOTES not in stated:
        return True
    return await _settled(db, practice_id, sha256)


async def _stated(db: AsyncSession, practice_id: str, sha256: str) -> set[str]:
    return {answer.notes for answer in await kept_answers(db, practice_id, sha256)}


async def _settled(db: AsyncSession, practice_id: str, sha256: str) -> bool:
    return sha256 in await settled_digests(db, practice_id, {sha256})


async def read_single_notes(
    db: AsyncSession, reading: FileReading, practice: Practice, files: Sequence[SentFile], *, until: Deadline
) -> None:
    await read_unread(db, reading.fields, practice, files, deadline=reading.deadline, until=until)
    for file in files:
        if await holds_several(db, practice.id, file.sha256):
            raise Invalid(f"{file.name} {SPLIT_FIRST}")


async def waits_to_be_split(db: AsyncSession, reader: FieldReader | None, practice: Practice, file: SentFile) -> bool:
    if reader is None or await _settled(db, practice.id, file.sha256):
        return False
    return waits_for_a_person(*await _read_now(db, reader, practice, file))


async def refuse_several(db: AsyncSession, reader: FieldReader | None, practice: Practice, file: SentFile) -> None:
    if reader is None or await _settled(db, practice.id, file.sha256):
        return
    answer, texts = await _read_now(db, reader, practice, file)
    if names_several(answer, texts):
        raise Invalid(f"{file.name} {SEVERAL_FOR_ONE}")
    if answer is None and len(texts) > 1:
        raise Unavailable(f"{file.name} {NOT_CHECKED}")


async def _read_now(
    db: AsyncSession, reader: FieldReader, practice: Practice, file: SentFile
) -> tuple[FileFieldsAnswer | None, tuple[str, ...]]:
    texts = await with_scanned_text(file.data, await page_texts(file.data), page_scanner(reader.pages))
    sent, lists = [FileToRead(file.name, file.sha256, texts)], await practice_lists(db, practice)
    deadline = Deadline.after(BACKGROUND_MODEL_SECONDS)
    [outcome] = await read_files(db, reader, practice.id, sent, lists, deadline=deadline)
    return outcome.answer, texts
