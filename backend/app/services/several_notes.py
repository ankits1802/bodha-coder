from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS
from app.ai.file_fields import FILE_TEXT_LIMIT, SEVERAL_NOTES, UNSURE_NOTES, FileFieldsAnswer
from app.core.config import BACKGROUND_MODEL_SECONDS
from app.core.deadlines import Deadline
from app.core.errors import Invalid
from app.models import Practice, SourceFile, SourcePart
from app.services.file_reads import (
    FieldReader,
    FileReading,
    FileToRead,
    SentFile,
    read_files,
    read_unread,
    stored_answer,
)
from app.services.note_files import page_texts
from app.services.practice_directory import practice_lists

__all__ = [
    "ReadPages",
    "holds_several",
    "names_several",
    "needs_split",
    "read_single_notes",
    "reads_as_several",
    "settled_digests",
]

SPLIT_FIRST = "holds several notes; split it or keep it as one note"


@dataclass(frozen=True)
class ReadPages:
    texts: Sequence[str]

    @property
    def seen_whole(self) -> bool:
        if len(self.texts) == 1:
            return True
        readable = all(len(text.strip()) >= MIN_TEXT_LAYER_CHARS for text in self.texts)
        return readable and sum(len(text) for text in self.texts) <= FILE_TEXT_LIMIT


def names_several(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    if answer is None:
        return False
    if answer.notes == SEVERAL_NOTES:
        return True
    return answer.notes == UNSURE_NOTES and any(text.strip() for text in texts)


def needs_split(answer: FileFieldsAnswer | None, texts: Sequence[str]) -> bool:
    return names_several(answer, texts) or not ReadPages(texts).seen_whole


async def settled_digests(db: AsyncSession, practice_id: str, digests: Collection[str]) -> set[str]:
    if not digests:
        return set()
    wanted = sorted(digests)
    whole = await db.scalars(
        select(SourceFile.sha256).where(
            SourceFile.practice_id == practice_id, SourceFile.sha256.in_(wanted), SourceFile.state == "whole"
        )
    )
    parts = await db.scalars(
        select(SourcePart.sha256).where(SourcePart.practice_id == practice_id, SourcePart.sha256.in_(wanted))
    )
    return {digest for digest in (*whole.all(), *parts.all()) if digest}


async def holds_several(db: AsyncSession, practice_id: str, sha256: str) -> bool:
    answer = await stored_answer(db, practice_id, sha256)
    if answer is None or answer.notes != SEVERAL_NOTES:
        return False
    return sha256 not in await settled_digests(db, practice_id, {sha256})


async def read_single_notes(
    db: AsyncSession, reading: FileReading, practice: Practice, files: Sequence[SentFile], *, until: Deadline
) -> None:
    await read_unread(db, reading.fields, practice, files, deadline=reading.deadline, until=until)
    for file in files:
        if await holds_several(db, practice.id, file.sha256):
            raise Invalid(f"{file.name} {SPLIT_FIRST}")


async def reads_as_several(db: AsyncSession, reader: FieldReader | None, practice: Practice, file: SentFile) -> bool:
    if reader is None:
        return False
    texts = await page_texts(file.data)
    sent, lists = [FileToRead(file.name, file.sha256, texts)], await practice_lists(db, practice)
    deadline = Deadline.after(BACKGROUND_MODEL_SECONDS)
    [outcome] = await read_files(db, reader, practice.id, sent, lists, deadline=deadline)
    if not names_several(outcome.answer, texts):
        return False
    return file.sha256 not in await settled_digests(db, practice.id, {file.sha256})
