from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.adapters.sftp import FileLink, Inbox, RemoteFile
from app.core.config import get_settings
from app.core.db import exclusive_job
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.errors import AppError, Unavailable
from app.core.plurals import counted
from app.core.security import digest
from app.models import ClaimAckFile, ClearinghouseConnection, Practice
from app.models.clearinghouse import POLL_ERROR_LENGTH
from app.services.claim_acks import AckOrigin, ingest_ack_file
from app.services.clearinghouse_settings import sftp_target

__all__ = ["CLOCK_SKEW", "MAX_BYTES_PER_POLL", "MAX_FILES_PER_POLL", "READ_TRIES", "poll_acknowledgments"]

logger = logging.getLogger("bodha.clearinghouse")
POLL_LOCK = "clearinghouse acknowledgments"
MB = 1024 * 1024
MAX_FILES_PER_POLL = 50
MAX_BYTES_PER_POLL = 100 * MB
READ_TRIES = 3
CLOCK_SKEW = timedelta(days=1)
POLL_FAILED = "the responses could not be checked"


@dataclass
class _Poll:
    db: AsyncSession
    store: ObjectStore
    connection: ClearinghouseConnection
    limit: int
    practice_id: str = field(init=False)
    connection_id: str = field(init=False)
    fetched: int = 0
    spent: int = 0
    too_large: int = 0
    unread: int = 0

    def __post_init__(self) -> None:
        self.practice_id, self.connection_id = self.connection.practice_id, self.connection.id

    def problem(self) -> str | None:
        if self.unread:
            return f"{counted(self.unread, 'response file')} could not be read"
        if self.too_large:
            return f"{counted(self.too_large, 'response file')} over the {self.limit // MB} MB limit"
        return None


async def poll_acknowledgments(db: AsyncSession, store: ObjectStore, link: FileLink, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    async with exclusive_job(db, POLL_LOCK) as held:
        if not held:
            return 0
        fetched = 0
        for connection_id in await _polled_connections(db):
            fetched += await _poll_safely(db, store, link, connection_id, now)
        return fetched


async def _polled_connections(db: AsyncSession) -> list[str]:
    query = (
        select(ClearinghouseConnection.id)
        .join(Practice, Practice.id == ClearinghouseConnection.practice_id)
        .where(
            ClearinghouseConnection.retired_at.is_(None),
            ClearinghouseConnection.transport == "sftp",
            Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
        )
        .order_by(ClearinghouseConnection.polled_at.asc().nulls_first(), ClearinghouseConnection.id)
    )
    return list(await db.scalars(query))


async def _poll_safely(db: AsyncSession, store: ObjectStore, link: FileLink, connection_id: str, now: datetime) -> int:
    poll = _Poll(db, store, await db.get_one(ClearinghouseConnection, connection_id), get_settings().max_upload_mb * MB)
    reason: str | None = None
    try:
        await _poll(poll, link)
        problem = poll.problem()
    except AppError as error:
        await db.rollback()
        problem, reason = error.message, error.code
    except Exception as error:
        await db.rollback()
        problem, reason = POLL_FAILED, type(error).__name__
    await _record_poll(db, connection_id, now, problem)
    _log(poll, reason)
    return poll.fetched


async def _poll(poll: _Poll, link: FileLink) -> None:
    connection = poll.connection
    since = await _response_floor(poll.db, connection) - CLOCK_SKEW
    async with link.inbox(sftp_target(connection), str(connection.inbound_folder)) as inbox:
        listed = [item for item in await inbox.listing() if item.modified >= since]
        for item in await _due(poll, listed):
            if poll.spent and poll.spent + item.size > MAX_BYTES_PER_POLL:
                break
            await _fetch(poll, inbox, item)


async def _response_floor(db: AsyncSession, connection: ClearinghouseConnection) -> datetime:
    first = await db.scalar(
        select(func.min(ClearinghouseConnection.created_at)).where(
            ClearinghouseConnection.practice_id == connection.practice_id,
            ClearinghouseConnection.transport == "sftp",
            ClearinghouseConnection.host == connection.host,
            ClearinghouseConnection.port == connection.port,
            ClearinghouseConnection.inbound_folder == connection.inbound_folder,
        )
    )
    return first or connection.created_at


async def _due(poll: _Poll, listed: list[RemoteFile]) -> list[RemoteFile]:
    fitting = [item for item in listed if item.size <= poll.limit]
    poll.too_large += len(listed) - len(fitting)
    fresh = await _unseen(poll.db, poll.practice_id, fitting)
    names = {digest(item.name) for item in fresh}
    tries = {key: count for key, count in poll.connection.read_failures.items() if key in names}
    if tries != poll.connection.read_failures:
        poll.connection.read_failures = tries
    due = [item for item in fresh if tries.get(digest(item.name), 0) < READ_TRIES]
    poll.unread += len(fresh) - len(due)
    return sorted(due, key=lambda item: item.modified)[:MAX_FILES_PER_POLL]


async def _fetch(poll: _Poll, inbox: Inbox, item: RemoteFile) -> None:
    key, tries = digest(item.name), dict(poll.connection.read_failures)
    poll.connection.read_failures = {**tries, key: tries.get(key, 0) + 1}
    await poll.db.commit()
    data = await inbox.read(item.name, limit=poll.limit)
    if data is None:
        poll.too_large += 1
        return
    poll.spent += len(data)
    try:
        await ingest_ack_file(poll.db, poll.store, _origin(poll, item.name), data)
        poll.connection.read_failures = {name: count for name, count in tries.items() if name != key}
        await poll.db.commit()
    except Exception as error:
        await poll.db.rollback()
        await poll.db.refresh(poll.connection)
        if isinstance(error, Unavailable):
            poll.connection.read_failures = tries
            await poll.db.commit()
        poll.unread += 1
        fields = {"practice": poll.practice_id, "reason": type(error).__name__}
        logger.warning("clearinghouse file unreadable", extra={"fields": fields})
        return
    poll.fetched += 1


def _origin(poll: _Poll, name: str) -> AckOrigin:
    return AckOrigin(poll.practice_id, "sftp", connection_id=poll.connection_id, remote_name=name)


async def _unseen(db: AsyncSession, practice_id: str, listed: list[RemoteFile]) -> list[RemoteFile]:
    by_digest = {digest(item.name): item for item in listed}
    if not by_digest:
        return []
    seen = set(
        await db.scalars(
            select(ClaimAckFile.remote_name_sha256).where(
                ClaimAckFile.practice_id == practice_id, ClaimAckFile.remote_name_sha256.in_(by_digest)
            )
        )
    )
    return [item for key, item in by_digest.items() if key not in seen]


async def _record_poll(db: AsyncSession, connection_id: str, now: datetime, problem: str | None) -> None:
    await db.execute(
        update(ClearinghouseConnection)
        .where(ClearinghouseConnection.id == connection_id)
        .values(polled_at=now, poll_error=problem[:POLL_ERROR_LENGTH] if problem else None)
        .execution_options(synchronize_session=False)
    )
    await db.commit()


def _log(poll: _Poll, reason: str | None) -> None:
    fields = {"practice": poll.practice_id}
    if reason is not None:
        logger.warning("clearinghouse poll failed", extra={"fields": {**fields, "reason": reason}})
    if poll.too_large:
        large = {**fields, "files": poll.too_large, "limit_mb": poll.limit // MB}
        logger.warning("clearinghouse file too large", extra={"fields": large})
    if poll.fetched:
        logger.info("clearinghouse responses fetched", extra={"fields": {**fields, "files": poll.fetched}})
