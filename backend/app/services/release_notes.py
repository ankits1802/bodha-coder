from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.db import exclusive_job
from app.core.errors import Unavailable
from app.models import HQ_REALM, Activity, User
from app.services.audit_log import record_activity

__all__ = [
    "LOCK_PREFIX",
    "MAILED",
    "NOTES_DIR",
    "RECIPIENT_FIELD",
    "SENT",
    "ReleaseNotes",
    "parse_notes",
    "release_notes",
    "send_release_notes",
]

logger = logging.getLogger("bodha.release_notes")
NOTES_DIR = Path(__file__).resolve().parent.parent / "release_notes"
NOTES_SUFFIX = ".txt"
SENT = "release notes sent"
MAILED = "release notes mailed"
RECIPIENT_FIELD = "recipient"
ACTIVE = "active"
LOCK_PREFIX = "release-notes:"


@dataclass(frozen=True)
class ReleaseNotes:
    release: str
    subject: str
    body: str


@dataclass(frozen=True)
class Recipient:
    id: str
    email: str


def parse_notes(release: str, text: str) -> ReleaseNotes:
    subject, _, body = text.strip().partition("\n")
    if not subject.strip() or not body.strip():
        raise ValueError(f"release notes {release} need a subject line and a body")
    return ReleaseNotes(release, subject.strip(), body.strip())


def release_notes(directory: Path = NOTES_DIR) -> list[ReleaseNotes]:
    if not directory.is_dir():
        raise FileNotFoundError(f"the release notes folder {directory} is missing from this build")
    files = sorted(directory.glob(f"*{NOTES_SUFFIX}"))
    return [parse_notes(path.stem, path.read_text(encoding="utf-8")) for path in files]


async def send_release_notes(db: AsyncSession, messenger: Messenger, notes: Sequence[ReleaseNotes]) -> int:
    sent = 0
    for note in notes:
        async with exclusive_job(db, LOCK_PREFIX + note.release) as held:
            sent += await _announce(db, messenger, note) if held else 0
    return sent


async def _announce(db: AsyncSession, messenger: Messenger, note: ReleaseNotes) -> int:
    if await _already_sent(db, note.release):
        await db.rollback()
        return 0
    people = await _hq_people(db)
    mailed = await _mailed(db, note.release)
    await db.commit()
    waiting = [person for person in people if person.id not in mailed]
    sent = 0
    for person in waiting:
        sent += await _mail_before_stopping(db, messenger, note, person)
    if people and sent == len(waiting):
        record_activity(db, None, SENT, practice_id=None, detail=f"{note.release}: {len(people)} of {len(people)}")
        await db.commit()
    return sent


async def _already_sent(db: AsyncSession, release: str) -> bool:
    found = await db.scalar(
        select(Activity.id).where(Activity.action == SENT, Activity.detail.startswith(f"{release}:")).limit(1)
    )
    return found is not None


async def _hq_people(db: AsyncSession) -> list[Recipient]:
    query = select(User.id, User.email).where(User.realm == HQ_REALM, User.status == ACTIVE).order_by(User.email)
    return [Recipient(user_id, email) for user_id, email in (await db.execute(query)).all()]


async def _mailed(db: AsyncSession, release: str) -> set[str]:
    rows = await db.scalars(
        select(Activity.changes).where(
            Activity.practice_id.is_(None), Activity.action == MAILED, Activity.detail == release
        )
    )
    return {
        str(item["after"]) for changes in rows.all() for item in changes or [] if item.get("field") == RECIPIENT_FIELD
    }


async def _mail_before_stopping(db: AsyncSession, messenger: Messenger, note: ReleaseNotes, person: Recipient) -> int:
    mailing = asyncio.ensure_future(_mail(db, messenger, note, person))
    try:
        return await asyncio.shield(mailing)
    except asyncio.CancelledError:
        await asyncio.wait([mailing])
        if not mailing.cancelled() and mailing.exception() is not None:
            logger.error("release notes %s: the mail in flight when the worker stopped failed", note.release)
        raise


async def _mail(db: AsyncSession, messenger: Messenger, note: ReleaseNotes, person: Recipient) -> int:
    try:
        await messenger.email(person.email, subject=note.subject, body=note.body)
    except Unavailable as error:
        logger.warning("release notes %s not sent to one HQ member: %s", note.release, error.message)
        return 0
    record_activity(db, None, MAILED, practice_id=None, detail=note.release, changes=[_recipient(person.id)])
    await db.commit()
    return 1


def _recipient(user_id: str) -> dict[str, Any]:
    return {"field": RECIPIENT_FIELD, "before": None, "after": user_id}
