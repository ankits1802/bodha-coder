from __future__ import annotations

import hashlib
from collections.abc import Collection
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.object_store import ObjectStore, source_file_key
from app.adapters.pdf_text import DocumentUnreadable
from app.core.db import violated_constraint
from app.core.deadlines import Deadline
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.core.plurals import counted
from app.core.roles import NOTE_KEEPERS
from app.models import Practice, SourceFile, SourceRead, new_id
from app.models.source_files import FILE_NAME_LENGTH
from app.models.upload_runs import UPLOAD_CHANNEL
from app.services.audit_log import SystemActor, record_access, record_system_access
from app.services.audit_projects import hold_project_open, open_project
from app.services.held_files import held_digests
from app.services.note_files import PDF_TYPE, REQUEST_READING_SECONDS, read_note_file
from app.services.trial_limits import ensure_trial_room
from app.services.upload_runs import system_run

__all__ = [
    "MAX_SOURCE_PAGES",
    "OPEN_STATES",
    "Arrival",
    "SentSource",
    "hold_arrival",
    "hold_source",
    "may_open",
    "open_sources",
    "original_file",
    "remove_source",
    "source_for",
]

MAX_SOURCE_PAGES = 400
ONE_FILE = "uq_source_files_practice_project_sha256"
OPEN_STATES = ("reading", "waiting", "splitting", "placing", "failed")
REMOVABLE = ("waiting", "placing", "failed")
HELD_TO_SPLIT = "held a file to split"
ALREADY_UPLOADED = "this file was already uploaded"
SPLIT_OR_BUSY = "this file can no longer be removed"


@dataclass(frozen=True)
class Arrival:
    practice: Practice
    channel: str
    name: str
    data: bytes
    by: SystemActor
    word: bool = False


@dataclass(frozen=True)
class SentSource:
    name: str
    data: bytes
    project_id: str | None = None
    word: bool = False


async def hold_arrival(db: AsyncSession, store: ObjectStore, arrival: Arrival) -> SourceFile:
    practice_id = arrival.practice.id
    digest = hashlib.sha256(arrival.data).hexdigest()
    held = await _held(db, practice_id, digest, None)
    if held is not None:
        return held
    source = SourceFile(
        id=new_id(),
        practice_id=practice_id,
        channel=arrival.channel,
        file_name=arrival.name[:FILE_NAME_LENGTH],
        kind="word" if arrival.word else "pdf",
        sha256=digest,
        size_bytes=len(arrival.data),
        pages=await _pages_of(arrival.name, arrival.data),
        state="reading",
    )
    source.upload_run_id = await system_run(db, arrival.practice, arrival.channel)
    await store.put(source_file_key(practice_id, source.id), arrival.data, content_type=PDF_TYPE)
    db.add(source)
    await db.flush()
    db.add(SourceRead(practice_id=practice_id, source_id=source.id))
    detail = f"{counted(source.pages, 'page')}, file {source.id}"
    record_system_access(db, arrival.by, practice_id, HELD_TO_SPLIT, detail=detail)
    return source


async def hold_source(db: AsyncSession, store: ObjectStore, actor: Actor, sent: SentSource) -> SourceFile:
    if sent.project_id is not None:
        await open_project(db, actor, sent.project_id)
    received = await read_note_file(sent.name, sent.data, until=Deadline.after(REQUEST_READING_SECONDS))
    sent = replace(sent, data=received.pdf, word=received.original is not None)
    pages = await _pages_of(sent.name, sent.data)
    digest = hashlib.sha256(sent.data).hexdigest()
    if await held_digests(db, actor.practice_id, {digest}, project_id=sent.project_id):
        raise Conflict(ALREADY_UPLOADED)
    held = await _held(db, actor.practice_id, digest, sent.project_id)
    if held is None or held.state == "failed":
        await ensure_trial_room(db, actor.own_practice, 1)
    if held is not None:
        return await _taken_up(db, held)
    source = _new_source(actor, sent, digest, pages)
    await store.put(source_file_key(actor.practice_id, source.id), sent.data, content_type=PDF_TYPE)
    await hold_project_open(db, sent.project_id)
    if not await _added(db, source):
        raise Conflict(ALREADY_UPLOADED)
    db.add(SourceRead(practice_id=actor.practice_id, source_id=source.id))
    record_access(db, actor, HELD_TO_SPLIT, detail=f"{counted(pages, 'page')}, file {source.id}")
    await db.commit()
    return source


async def _pages_of(name: str, data: bytes) -> int:
    try:
        pages = await documents.page_count(data)
    except DocumentUnreadable as error:
        raise Invalid(f"{name} is not a readable PDF") from error
    if pages > MAX_SOURCE_PAGES:
        raise Invalid(f"{name} is too long to split: {pages} pages, limit {MAX_SOURCE_PAGES}")
    return pages


async def _held(db: AsyncSession, practice_id: str, digest: str, project_id: str | None) -> SourceFile | None:
    return await db.scalar(
        select(SourceFile)
        .where(
            SourceFile.practice_id == practice_id,
            SourceFile.project_id.is_not_distinct_from(project_id),
            SourceFile.sha256 == digest,
            SourceFile.state != "removed",
        )
        .with_for_update()
    )


async def _taken_up(db: AsyncSession, held: SourceFile) -> SourceFile:
    if held.state == "split":
        raise Conflict(ALREADY_UPLOADED)
    if held.state == "failed":
        held.state, held.error = "reading", None
        db.add(SourceRead(practice_id=held.practice_id, source_id=held.id))
    await db.commit()
    return held


def _new_source(actor: Actor, sent: SentSource, digest: str, pages: int) -> SourceFile:
    return SourceFile(
        id=new_id(),
        practice_id=actor.practice_id,
        project_id=sent.project_id,
        uploaded_by=actor.user.id,
        channel=UPLOAD_CHANNEL,
        file_name=sent.name[:FILE_NAME_LENGTH],
        kind="word" if sent.word else "pdf",
        sha256=digest,
        size_bytes=len(sent.data),
        pages=pages,
        state="reading",
    )


async def _added(db: AsyncSession, source: SourceFile) -> bool:
    try:
        async with db.begin_nested():
            db.add(source)
            await db.flush()
    except IntegrityError as error:
        if violated_constraint(error) != ONE_FILE:
            raise
        return False
    return True


async def source_for(db: AsyncSession, actor: Actor, source_id: str, *, locked: bool = False) -> SourceFile:
    query = select(SourceFile).where(SourceFile.id == source_id, SourceFile.practice_id == actor.practice_id)
    source = await db.scalar(query.with_for_update() if locked else query)
    if source is None or not may_open(actor, source):
        raise NotFound("file not found")
    return source


def may_open(actor: Actor, source: SourceFile) -> bool:
    return actor.role in NOTE_KEEPERS or source.uploaded_by == actor.user.id


async def open_sources(
    db: AsyncSession, actor: Actor, *, project_id: str | None, states: Collection[str] = OPEN_STATES
) -> list[SourceFile]:
    query = select(SourceFile).where(
        SourceFile.practice_id == actor.practice_id,
        SourceFile.project_id.is_not_distinct_from(project_id),
        SourceFile.state.in_(sorted(states)),
    )
    if actor.role not in NOTE_KEEPERS:
        query = query.where(SourceFile.uploaded_by == actor.user.id)
    return list((await db.scalars(query.order_by(SourceFile.created_at, SourceFile.id))).all())


async def original_file(db: AsyncSession, store: ObjectStore, actor: Actor, source_id: str) -> bytes:
    source = await source_for(db, actor, source_id)
    data = await store.get(source_file_key(source.practice_id, source.id))
    record_access(db, actor, "opened an original file", detail=f"file {source.id}")
    await db.commit()
    return data


async def remove_source(db: AsyncSession, actor: Actor, source_id: str) -> SourceFile:
    source = await source_for(db, actor, source_id, locked=True)
    if source.state not in REMOVABLE:
        raise Conflict(SPLIT_OR_BUSY)
    source.state = "removed"
    record_access(db, actor, "removed a file held to split", detail=f"file {source.id}")
    await db.commit()
    return source
