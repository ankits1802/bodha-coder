from __future__ import annotations

import hashlib
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.object_store import ObjectStore, source_file_key
from app.adapters.pdf_text import DocumentUnreadable
from app.core.db import violated_constraint
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.core.plurals import counted
from app.core.roles import NOTE_KEEPERS
from app.models import SourceFile, SourceRead, new_id
from app.models.source_files import FILE_NAME_LENGTH
from app.models.upload_runs import UPLOAD_CHANNEL
from app.services.audit_log import record_access
from app.services.audit_projects import hold_project_open, open_project
from app.services.held_files import held_digests
from app.services.note_files import PDF_TYPE, check_pdf

__all__ = [
    "MAX_SOURCE_PAGES",
    "OPEN_STATES",
    "SentSource",
    "hold_source",
    "open_sources",
    "original_file",
    "remove_source",
    "source_for",
]

MAX_SOURCE_PAGES = 400
ONE_FILE = "uq_source_files_practice_project_sha256"
OPEN_STATES = ("reading", "waiting", "splitting", "placing", "failed")
REMOVABLE = ("waiting", "placing", "failed")
ALREADY_UPLOADED = "this file was already uploaded"
SPLIT_OR_BUSY = "this file can no longer be removed"


@dataclass(frozen=True)
class SentSource:
    name: str
    data: bytes
    project_id: str | None = None


async def hold_source(db: AsyncSession, store: ObjectStore, actor: Actor, sent: SentSource) -> SourceFile:
    if sent.project_id is not None:
        await open_project(db, actor, sent.project_id)
    check_pdf(sent.name, sent.data)
    pages = await _pages_of(sent)
    digest = hashlib.sha256(sent.data).hexdigest()
    if await held_digests(db, actor.practice_id, {digest}, project_id=sent.project_id):
        raise Conflict(ALREADY_UPLOADED)
    held = await _held(db, actor, digest, sent.project_id)
    if held is not None:
        return await _taken_up(db, held)
    source = _new_source(actor, sent, digest, pages)
    await store.put(source_file_key(actor.practice_id, source.id), sent.data, content_type=PDF_TYPE)
    await hold_project_open(db, sent.project_id)
    if not await _added(db, source):
        raise Conflict(ALREADY_UPLOADED)
    db.add(SourceRead(practice_id=actor.practice_id, source_id=source.id))
    record_access(db, actor, "held a file to split", detail=f"{counted(pages, 'page')}, file {source.id}")
    await db.commit()
    return source


async def _pages_of(sent: SentSource) -> int:
    try:
        pages = await documents.page_count(sent.data)
    except DocumentUnreadable as error:
        raise Invalid(f"{sent.name} is not a readable PDF") from error
    if pages > MAX_SOURCE_PAGES:
        raise Invalid(f"{sent.name} is too long to split: {pages} pages, limit {MAX_SOURCE_PAGES}")
    return pages


async def _held(db: AsyncSession, actor: Actor, digest: str, project_id: str | None) -> SourceFile | None:
    return await db.scalar(
        select(SourceFile)
        .where(
            SourceFile.practice_id == actor.practice_id,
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
        kind="pdf",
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
    if source is None or not _may_open(actor, source):
        raise NotFound("file not found")
    return source


def _may_open(actor: Actor, source: SourceFile) -> bool:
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
