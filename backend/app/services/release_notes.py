from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.errors import Unavailable
from app.models import HQ_REALM, Activity, User
from app.services.audit_log import record_activity

__all__ = ["NOTES_DIR", "SENT", "ReleaseNotes", "parse_notes", "release_notes", "send_release_notes"]

logger = logging.getLogger("bodha.release_notes")
NOTES_DIR = Path(__file__).resolve().parent.parent / "release_notes"
NOTES_SUFFIX = ".txt"
SENT = "release notes sent"
ACTIVE = "active"
LOCK_PREFIX = "release-notes:"


@dataclass(frozen=True)
class ReleaseNotes:
    release: str
    subject: str
    body: str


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
        sent += await _announce(db, messenger, note)
    return sent


async def _announce(db: AsyncSession, messenger: Messenger, note: ReleaseNotes) -> int:
    lock = func.pg_try_advisory_xact_lock(func.hashtextextended(LOCK_PREFIX + note.release, 0))
    if not await db.scalar(select(lock)) or await _already_sent(db, note.release):
        await db.rollback()
        return 0
    people = await _hq_people(db)
    sent = 0
    for email in people:
        sent += await _send(messenger, email, note)
    if sent:
        record_activity(db, None, SENT, practice_id=None, detail=f"{note.release}: {sent} of {len(people)}")
    await db.commit()
    return sent


async def _already_sent(db: AsyncSession, release: str) -> bool:
    found = await db.scalar(
        select(Activity.id).where(Activity.action == SENT, Activity.detail.startswith(f"{release}:")).limit(1)
    )
    return found is not None


async def _hq_people(db: AsyncSession) -> list[str]:
    query = select(User.email).where(User.realm == HQ_REALM, User.status == ACTIVE).order_by(User.email)
    return list((await db.scalars(query)).all())


async def _send(messenger: Messenger, email: str, note: ReleaseNotes) -> int:
    try:
        await messenger.email(email, subject=note.subject, body=note.body)
    except Unavailable as error:
        logger.warning("release notes %s not sent to one HQ member: %s", note.release, error.message)
        return 0
    return 1
