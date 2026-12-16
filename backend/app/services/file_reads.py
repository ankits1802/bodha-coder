from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from time import monotonic

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient, ModelReply, ModelRequest
from app.ai.errors import ModelError
from app.ai.file_fields import (
    FILE_FIELDS_VERSION,
    FieldLists,
    FileFieldsAnswer,
    FileText,
    file_fields_request,
    read_file_fields,
    request_key,
)
from app.core.config import IN_REQUEST_MODEL_SECONDS, get_settings
from app.core.model_prices import PriceBook
from app.models import Note, Practice
from app.models.file_reads import FILE_READ_MODEL_LENGTH, FileRead
from app.services.note_files import page_texts
from app.services.practice_directory import practice_lists

__all__ = [
    "FieldReader",
    "FileToRead",
    "SentFile",
    "note_answer",
    "read_files",
    "read_unread",
    "stored_answer",
    "text_answer",
    "unread_digests",
]

logger = logging.getLogger("bodha.file_reads")


@dataclass(frozen=True)
class FieldReader:
    client: ModelClient
    prices: PriceBook


@dataclass(frozen=True)
class FileToRead:
    name: str
    sha256: str
    pages: tuple[str, ...]


@dataclass(frozen=True)
class SentFile:
    name: str
    sha256: str
    data: bytes


@dataclass(frozen=True)
class _Asked:
    answer: FileFieldsAnswer | None
    replies: tuple[ModelReply, ...]


@dataclass(frozen=True)
class _Gate:
    slots: asyncio.Semaphore
    seconds: float
    ends_at: float


async def read_files(
    db: AsyncSession,
    reader: FieldReader | None,
    practice_id: str,
    files: Sequence[FileToRead],
    lists: FieldLists,
    *,
    seconds: float = IN_REQUEST_MODEL_SECONDS,
) -> list[FileFieldsAnswer | None]:
    texts = [FileText(file.name, file.pages) for file in files]
    requests = [file_fields_request(text, lists) for text in texts]
    keys = [(file.sha256, request_key(request)) for file, request in zip(files, requests, strict=True)]
    known = await _cached(db, practice_id, set(keys))
    wanted = {key: index for index, key in enumerate(keys) if key not in known}
    gate = _gate(seconds)
    asked = await asyncio.gather(*(_ask(reader, gate, requests[index], texts[index]) for index in wanted.values()))
    fresh = dict(zip(wanted, asked, strict=True))
    if reader is not None:
        for key in wanted:
            _record(db, reader.prices, (practice_id, key[0], key[1]), fresh[key])
    return [known[key] if key in known else fresh[key].answer for key in keys]


async def read_unread(
    db: AsyncSession, reader: FieldReader | None, practice: Practice, files: Sequence[SentFile]
) -> None:
    if reader is None:
        return
    unread = await unread_digests(db, practice.id, {file.sha256 for file in files})
    sent = [
        FileToRead(file.name, file.sha256, await asyncio.to_thread(page_texts, file.data))
        for file in files
        if file.sha256 in unread
    ]
    if sent:
        await read_files(db, reader, practice.id, sent, await practice_lists(db, practice))


async def stored_answer(db: AsyncSession, practice_id: str, file_sha256: str) -> FileFieldsAnswer | None:
    answer = await db.scalar(
        select(FileRead.answer)
        .where(
            FileRead.practice_id == practice_id,
            FileRead.file_sha256 == file_sha256,
            FileRead.answer.is_not(None),
        )
        .order_by(FileRead.created_at.desc(), FileRead.id.desc())
        .limit(1)
    )
    return FileFieldsAnswer.model_validate(answer) if answer else None


async def unread_digests(db: AsyncSession, practice_id: str, digests: Collection[str]) -> set[str]:
    if not digests:
        return set()
    read = await db.scalars(
        select(FileRead.file_sha256).where(
            FileRead.practice_id == practice_id,
            FileRead.file_sha256.in_(sorted(digests)),
            FileRead.answer.is_not(None),
        )
    )
    return set(digests) - set(read.all())


async def note_answer(
    db: AsyncSession, reader: FieldReader | None, note: Note, text: str | None
) -> FileFieldsAnswer | None:
    stored = await stored_answer(db, note.practice_id, note.file_sha256)
    return stored if stored is not None else await text_answer(db, reader, note, text)


async def text_answer(
    db: AsyncSession, reader: FieldReader | None, note: Note, text: str | None
) -> FileFieldsAnswer | None:
    if reader is None or not (text or "").strip():
        return None
    lists = await practice_lists(db, await db.get_one(Practice, note.practice_id))
    found = FileToRead(note.file_name, note.file_sha256, (text or "",))
    answers = await read_files(db, reader, note.practice_id, [found], lists)
    return answers[0]


async def _cached(
    db: AsyncSession, practice_id: str, keys: Collection[tuple[str, str]]
) -> dict[tuple[str, str], FileFieldsAnswer]:
    if not keys:
        return {}
    rows = await db.execute(
        select(FileRead.file_sha256, FileRead.request_sha256, FileRead.answer)
        .where(
            FileRead.practice_id == practice_id,
            FileRead.request_sha256.in_(sorted({request for _, request in keys})),
            FileRead.answer.is_not(None),
        )
        .order_by(FileRead.created_at)
    )
    found = ((file, request, answer) for file, request, answer in rows.tuples() if answer and (file, request) in keys)
    return {(file, request): FileFieldsAnswer.model_validate(answer) for file, request, answer in found}


def _gate(seconds: float) -> _Gate:
    settings = get_settings()
    slots = asyncio.Semaphore(settings.file_read_concurrency)
    return _Gate(slots, float(settings.file_read_timeout_seconds), monotonic() + seconds)


async def _ask(reader: FieldReader | None, gate: _Gate, request: ModelRequest, text: FileText) -> _Asked:
    if reader is None:
        return _Asked(None, ())
    async with gate.slots:
        if monotonic() >= gate.ends_at:
            return _Asked(None, ())
        try:
            async with asyncio.timeout(gate.seconds):
                reply = await reader.client.generate(request.prompt, schema=request.schema, system=request.system)
        except ModelError as error:
            logger.warning("a file's fields were not read (%s)", type(error).__name__)
            return _Asked(None, error.spent)
        except TimeoutError:
            logger.warning("a file's fields were not read within %g s", gate.seconds)
            return _Asked(None, ())
    return _Asked(read_file_fields(reply.text, text), (reply,))


def _record(db: AsyncSession, prices: PriceBook, keys: tuple[str, str, str], asked: _Asked) -> None:
    if not asked.replies:
        return
    practice_id, file_sha256, request_sha256 = keys
    costing = prices.costing(asked.replies)
    row = FileRead(
        practice_id=practice_id,
        file_sha256=file_sha256,
        request_sha256=request_sha256,
        prompt_version=FILE_FIELDS_VERSION,
        model=asked.replies[-1].model[:FILE_READ_MODEL_LENGTH],
        input_tokens=sum(reply.input_tokens for reply in asked.replies),
        output_tokens=sum(reply.output_tokens for reply in asked.replies),
        cost_microusd=costing.microusd if costing is not None else None,
        price_snapshot=costing.snapshot if costing is not None else None,
    )
    if asked.answer is not None:
        row.answer = asked.answer.model_dump(mode="json")
    db.add(row)
