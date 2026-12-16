from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Activity
from app.services.audit_log import record_activity

__all__ = ["READ_LATER", "READ_TRIES", "READ_WAIT", "MessageReads", "ReadTries", "read_tries", "record_read_later"]

READ_LATER = "email intake read later"
READ_TRIES = 6
READ_WAIT = timedelta(minutes=10)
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


async def read_tries(db: AsyncSession, message: MessageReads) -> ReadTries:
    rows = await db.scalars(
        select(Activity.changes).where(
            Activity.practice_id == message.practice_id,
            Activity.action == READ_LATER,
            Activity.changes.contains([message.marker]),
        )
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
    changes = [message.marker, {"field": TRIED_FIELD, "before": None, "after": now.isoformat()}]
    record_activity(db, None, READ_LATER, practice_id=message.practice_id, detail=detail, changes=changes)
