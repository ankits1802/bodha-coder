from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.gemini_failures import refusal_text
from app.adapters.ocr import PageReader
from app.ai.contracts import ModelClient, ModelReply, ModelRequest
from app.ai.errors import ModelRefused, ModelRequestRejected, ModelTooLong, spent_replies
from app.ai.file_fields import (
    FILE_FIELDS_VERSION,
    FieldLists,
    FileFieldsAnswer,
    FileText,
    file_fields_request,
    read_file_fields,
    request_key,
)
from app.core.config import BACKGROUND_MODEL_SECONDS, get_settings
from app.core.db import side_session
from app.core.deadlines import Deadline
from app.core.model_prices import PriceBook
from app.models import Note, Practice
from app.models.file_reads import FILE_READ_MODEL_LENGTH, FileRead
from app.services.note_files import page_texts
from app.services.practice_directory import practice_lists

__all__ = [
    "ANSWERED",
    "FILE_READ_REFUSED",
    "REFUSED",
    "UNREAD",
    "FieldReader",
    "FileReading",
    "FileToRead",
    "ReadOutcome",
    "SentFile",
    "kept_answers",
    "note_answer",
    "read_files",
    "read_unread",
    "stated_answer",
    "stored_answer",
    "transcription_answer",
    "unread_digests",
]

ReadState = Literal["answered", "refused", "unread"]
ANSWERED: ReadState = "answered"
REFUSED: ReadState = "refused"
UNREAD: ReadState = "unread"
FILE_READ_REFUSED = "Gemini refused the request to read a file"
ACCOUNT_REFUSALS = frozenset(
    {HTTPStatus.UNAUTHORIZED, HTTPStatus.PAYMENT_REQUIRED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND}
)

logger = logging.getLogger("bodha.file_reads")


@dataclass(frozen=True)
class FieldReader:
    client: ModelClient
    prices: PriceBook
    model: str
    pages: PageReader | None = None


@dataclass(frozen=True)
class FileReading:
    fields: FieldReader | None
    deadline: Deadline


@dataclass(frozen=True)
class FileToRead:
    name: str
    sha256: str
    pages: tuple[str, ...]
    transcribed: bool = False


@dataclass(frozen=True)
class SentFile:
    name: str
    sha256: str
    data: bytes


@dataclass(frozen=True)
class ReadOutcome:
    answer: FileFieldsAnswer | None
    state: ReadState

    @property
    def settled(self) -> bool:
        return self.state != UNREAD


@dataclass(frozen=True)
class _Asked:
    answer: FileFieldsAnswer | None
    replies: tuple[ModelReply, ...]
    state: ReadState


@dataclass(frozen=True)
class _Gate:
    slots: asyncio.Semaphore
    seconds: float
    deadline: Deadline


NOT_ASKED = _Asked(None, (), UNREAD)


async def read_files(
    db: AsyncSession,
    reader: FieldReader | None,
    practice_id: str,
    files: Sequence[FileToRead],
    lists: FieldLists,
    *,
    deadline: Deadline,
) -> list[ReadOutcome]:
    if reader is None:
        return [ReadOutcome(None, UNREAD) for _ in files]
    texts = [FileText(file.name, file.pages, file.transcribed) for file in files]
    requests = [file_fields_request(text, lists) for text in texts]
    keys = [(file.sha256, request_key(request, reader.model)) for file, request in zip(files, requests, strict=True)]
    known = await _cached(db, practice_id, set(keys))
    await db.commit()
    wanted = {key: index for index, key in enumerate(keys) if key not in known}
    gate = _gate(deadline)
    asked = await asyncio.gather(*(_ask(reader, gate, requests[index], texts[index]) for index in wanted.values()))
    fresh = dict(zip(wanted, asked, strict=True))
    await _keep_spend(db, reader.prices, practice_id, fresh)
    return [ReadOutcome(known[key], ANSWERED) if key in known else _outcome(fresh[key]) for key in keys]


async def read_unread(
    db: AsyncSession,
    reader: FieldReader | None,
    practice: Practice,
    files: Sequence[SentFile],
    *,
    deadline: Deadline,
    until: Deadline | None = None,
) -> None:
    if reader is None:
        return
    unread = await unread_digests(db, practice.id, {file.sha256 for file in files})
    sent = [
        FileToRead(file.name, file.sha256, await page_texts(file.data, until=until))
        for file in files
        if file.sha256 in unread
    ]
    if sent:
        await read_files(db, reader, practice.id, sent, await practice_lists(db, practice), deadline=deadline)


async def stored_answer(db: AsyncSession, practice_id: str, file_sha256: str) -> FileFieldsAnswer | None:
    answers = await kept_answers(db, practice_id, file_sha256)
    return next((answer for answer in answers if not answer.transcribed), answers[0] if answers else None)


async def stated_answer(db: AsyncSession, practice_id: str, file_sha256: str) -> FileFieldsAnswer | None:
    answers = await kept_answers(db, practice_id, file_sha256)
    return next((answer for answer in answers if answer.transcribed), answers[0] if answers else None)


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
    kept = await stated_answer(db, note.practice_id, note.file_sha256)
    if kept is not None:
        return kept
    return await _read_note_text(db, reader, note, FileToRead(note.file_name, note.file_sha256, (text or "",)))


async def transcription_answer(
    db: AsyncSession, reader: FieldReader | None, note: Note, transcription: str
) -> FileFieldsAnswer | None:
    kept = await stated_answer(db, note.practice_id, note.file_sha256)
    if kept is not None and kept.transcribed:
        return kept
    file = FileToRead(note.file_name, note.file_sha256, (transcription,), transcribed=True)
    return await _read_note_text(db, reader, note, file)


async def _read_note_text(
    db: AsyncSession, reader: FieldReader | None, note: Note, file: FileToRead
) -> FileFieldsAnswer | None:
    if reader is None or not "".join(file.pages).strip():
        return None
    lists = await practice_lists(db, await db.get_one(Practice, note.practice_id))
    deadline = Deadline.after(BACKGROUND_MODEL_SECONDS)
    [outcome] = await read_files(db, reader, note.practice_id, [file], lists, deadline=deadline)
    return outcome.answer


async def kept_answers(db: AsyncSession, practice_id: str, file_sha256: str) -> list[FileFieldsAnswer]:
    rows = await db.scalars(
        select(FileRead.answer)
        .where(
            FileRead.practice_id == practice_id,
            FileRead.file_sha256 == file_sha256,
            FileRead.answer.is_not(None),
        )
        .order_by(FileRead.created_at.desc(), FileRead.id.desc())
    )
    return [FileFieldsAnswer.model_validate(answer) for answer in rows.all() if answer]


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


def _gate(deadline: Deadline) -> _Gate:
    settings = get_settings()
    slots = asyncio.Semaphore(settings.file_read_concurrency)
    return _Gate(slots, float(settings.file_read_timeout_seconds), deadline)


async def _ask(reader: FieldReader, gate: _Gate, request: ModelRequest, text: FileText) -> _Asked:
    async with gate.slots:
        seconds = gate.deadline.capped(gate.seconds)
        if seconds <= 0:
            return NOT_ASKED
        try:
            async with asyncio.timeout(seconds):
                reply = await reader.client.generate(request.prompt, schema=request.schema, system=request.system)
        except TimeoutError:
            logger.warning("a file's fields were not read within %g s; what the call spent is not known", seconds)
            return NOT_ASKED
        except Exception as error:
            return _failed(error)
    return _answered(reply, text)


def _failed(error: Exception) -> _Asked:
    if isinstance(error, ModelRequestRejected) and not isinstance(error, ModelTooLong):
        logger.error("%s (%s)", FILE_READ_REFUSED, refusal_text(error))
    else:
        logger.warning("a file's fields were not read (%s)", type(error).__name__)
    return _Asked(None, spent_replies(error), _state_after(error))


def _state_after(error: Exception) -> ReadState:
    if isinstance(error, ModelRequestRejected):
        return UNREAD if error.status in ACCOUNT_REFUSALS else REFUSED
    return REFUSED if isinstance(error, ModelRefused) else UNREAD


def _answered(reply: ModelReply, text: FileText) -> _Asked:
    try:
        answer = read_file_fields(reply.text, text)
    except Exception as error:
        logger.warning("a file's answer was not read (%s)", type(error).__name__)
        return _Asked(None, (reply,), UNREAD)
    return _Asked(answer, (reply,), REFUSED if answer is None else ANSWERED)


def _outcome(asked: _Asked) -> ReadOutcome:
    return ReadOutcome(asked.answer, asked.state)


async def _keep_spend(
    db: AsyncSession, prices: PriceBook, practice_id: str, fresh: dict[tuple[str, str], _Asked]
) -> None:
    rows = [_row(prices, (practice_id, *key), asked) for key, asked in fresh.items() if asked.replies]
    if not rows:
        return
    async with side_session(db) as spend:
        spend.add_all(rows)
        await spend.commit()


def _row(prices: PriceBook, keys: tuple[str, str, str], asked: _Asked) -> FileRead:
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
    return row
