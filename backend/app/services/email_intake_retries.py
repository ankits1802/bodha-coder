from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Activity
from app.services.audit_log import record_activity

__all__ = [
    "FAILED",
    "READ_LATER",
    "READ_TRIES",
    "READ_WAIT",
    "MessageReads",
    "ReadTries",
    "failed_tries",
    "read_tries",
    "record_failed_try",
    "record_read_later",
]

READ_LATER = "email intake read later"
FAILED = "email intake failed"
READ_TRIES = 6
READ_WAIT_MINUTES = 10
READ_WAIT = timedelta(minutes=READ_WAIT_MINUTES)
MESSAGE_FIELD = "message"
TRIED_FIELD = "tried at"


@dataclass(frozen=True)
class MessageReads:
    practice_id: str
    message_key: str
    address_id: str

    @property
    def marker(self) -> dict[str, str | None]:
        return {"field": MESSAGE_FIELD, "before": None, "after": f"{self.message_key} to {self.address_id}"}


@dataclass(frozen=True)
class ReadTries:
    count: int
    last: datetime | None

    def waiting(self, now: datetime) -> bool:
        return self.last is not None and now - self.last < READ_WAIT

    @property
    def last_try(self) -> bool:
        return self.count + 1 >= READ_TRIES

    @property
    def used_up(self) -> bool:
        return self.count >= READ_TRIES


async def read_tries(db: AsyncSession, message: MessageReads) -> ReadTries:
    return await _tries(db, READ_LATER, Activity.practice_id == message.practice_id, message.marker)


async def failed_tries(db: AsyncSession, message_key: str) -> ReadTries:
    return await _tries(db, FAILED, Activity.practice_id.is_(None), _failed_marker(message_key))


async def _tries(db: AsyncSession, action: str, whose: ColumnElement[bool], marker: dict[str, str | None]) -> ReadTries:
    rows = await db.scalars(
        select(Activity.changes).where(whose, Activity.action == action, Activity.changes.contains([marker]))
    )
    times = [
        datetime.fromisoformat(str(item["after"]))
        for changes in rows.all()
        for item in changes or []
        if item.get("field") == TRIED_FIELD
    ]
    return ReadTries(len(times), max(times, default=None))


def record_read_later(db: AsyncSession, message: MessageReads, now: datetime, unread: int) -> None:
    detail = f"{unread} of an email's files could not be read now; Bodha reads them again later"
    changes = [message.marker, _tried_at(now)]
    record_activity(db, None, READ_LATER, practice_id=message.practice_id, detail=detail, changes=changes)


def record_failed_try(db: AsyncSession, message_key: str, now: datetime, tries: ReadTries, error: Exception) -> None:
    kind = type(error).__name__
    if tries.last_try:
        detail = f"an email could not be taken in after {READ_TRIES} tries ({kind}); Bodha left it unread"
    else:
        detail = f"an email could not be taken in ({kind}); Bodha tries it again in {READ_WAIT_MINUTES} minutes"
    changes = [_failed_marker(message_key), _tried_at(now)]
    record_activity(db, None, FAILED, practice_id=None, detail=detail, changes=changes)


def _failed_marker(message_key: str) -> dict[str, str | None]:
    return {"field": MESSAGE_FIELD, "before": None, "after": message_key}


def _tried_at(now: datetime) -> dict[str, str | None]:
    return {"field": TRIED_FIELD, "before": None, "after": now.isoformat()}
