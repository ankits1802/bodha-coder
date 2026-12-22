from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.deps import ACTIVE_PRACTICE_STATUSES, Actor
from app.core.each import each_apart
from app.core.errors import Unavailable
from app.core.roles import ADMIN_ROLE, NOTE_READERS
from app.models import LANES, Activity, Note, Practice, PracticeMembership, User
from app.services.attention import (
    ADMIN_INBOX,
    PROVIDER_WAITS,
    AttentionItem,
    items_for,
    mark_escalated,
    practice_attention,
    unread_admin_inbox,
)
from app.services.audit_guard import outside_audits
from app.services.audit_log import record_activity
from app.services.mail_ledger import mail_before_stopping, mailed_to, record_mailed
from app.services.memberships import active_members
from app.services.today_figures import LevelShare, level_share
from app.services.worklists import LANE_NAMES, QUEUE_STATUSES, lane_counts

logger = logging.getLogger("bodha.digests")
DIGEST_TIME = time(7)
DIGEST_SENT = "digest sent"
DIGEST_MAILED = "digest mailed"
PREFERENCE_CHANGED = "digest preference"
HELP_HEADING = "Needs your help"
LEVEL_SHARE_LABEL = "Level correct in the last 7 days"
SHARE_DAYS = timedelta(days=7)


@dataclass(frozen=True)
class DigestPractice:
    id: str
    name: str
    day: date
    zone: ZoneInfo


@dataclass(frozen=True)
class Recipient:
    id: str
    email: str
    role: str
    wants_summary: bool


@dataclass(frozen=True)
class DigestParts:
    lanes: dict[str, dict[str, int]]
    assigned: int
    help: list[tuple[AttentionItem, int]]
    summary: bool
    level_share: LevelShare | None = None


async def send_due_digests(db: AsyncSession, messenger: Messenger, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")

    async def send(practice: DigestPractice) -> int:
        if await _sent_today(db, practice):
            return 0
        return await _send_practice_digest(db, messenger, practice, now)

    sent = await each_apart(db, await _due_practices(db, now), send, job="daily summaries")
    await db.commit()
    return sent


def digest_text(practice: DigestPractice, parts: DigestParts) -> str:
    url = get_settings().app_url
    lines = [f"{practice.name}, {practice.day.strftime('%A %d %B %Y')}", ""]
    if parts.help:
        lines.append(HELP_HEADING)
        for item, count in parts.help:
            lines.extend([f"{item.label}: {count}", f"{url}{item.path}"])
        lines.append("")
    if parts.summary:
        lines.extend(_summary_lines(parts))
    lines.append(f"Open Today: {url}/today")
    return "\n".join(lines)


def digest_subject(practice: DigestPractice, parts: DigestParts) -> str:
    return f"Needs your help at {practice.name}" if parts.help else f"Daily summary for {practice.name}"


def _summary_lines(parts: DigestParts) -> list[str]:
    lanes = parts.lanes
    waiting = sum(item["total"] for item in lanes.values())
    due_soon = sum(item["due_soon"] for item in lanes.values())
    return [
        f"Waiting for review: {waiting}",
        *(f"{LANE_NAMES[lane]}: {lanes[lane]['total']}" for lane in LANES),
        f"Due within 24 hours: {due_soon}",
        f"Assigned to you: {parts.assigned}",
        *_share_lines(parts.level_share),
        "",
    ]


def _share_lines(share: LevelShare | None) -> list[str]:
    if share is None or share.percent is None:
        return []
    return [f"{LEVEL_SHARE_LABEL}: {share.percent}% ({share.correct} of {share.read})"]


async def set_digest_preference(db: AsyncSession, actor: Actor, *, enabled: bool) -> bool:
    actor.user.notify_digest = enabled
    record_activity(db, actor, PREFERENCE_CHANGED, practice_id=actor.practice_id, detail="on" if enabled else "off")
    await db.commit()
    return actor.user.notify_digest


async def _due_practices(db: AsyncSession, now: datetime) -> list[DigestPractice]:
    rows = await db.execute(
        select(Practice.id, Practice.name, Practice.time_zone, Practice.renews_on)
        .where(Practice.status.in_(ACTIVE_PRACTICE_STATUSES))
        .order_by(Practice.created_at)
    )
    due: list[DigestPractice] = []
    for practice_id, name, zone_name, renews_on in rows.all():
        zone = zone_named(zone_name)
        local = now.astimezone(zone)
        if local.time() >= DIGEST_TIME and (renews_on is None or renews_on >= local.date()):
            due.append(DigestPractice(practice_id, name, local.date(), zone))
    return due


async def _sent_today(db: AsyncSession, practice: DigestPractice) -> bool:
    sent_before = await db.scalar(
        select(Activity.id)
        .where(
            Activity.practice_id == practice.id,
            Activity.action == DIGEST_SENT,
            Activity.detail == practice.day.isoformat(),
        )
        .limit(1)
    )
    return sent_before is not None


async def _send_practice_digest(db: AsyncSession, messenger: Messenger, practice: DigestPractice, now: datetime) -> int:
    lanes = await lane_counts(db, practice.id, now=now)
    assigned = await _assigned_counts(db, practice.id)
    counts = await practice_attention(db, practice.id, now=now)
    people = await _recipients(db, practice.id)
    inbox = await unread_admin_inbox(db, practice.id, [person.id for person in people if person.role == ADMIN_ROLE])
    share = await level_share(db, practice.id, start=now - SHARE_DAYS, end=now)
    mailed = await mailed_to(db, DIGEST_MAILED, practice_id=practice.id, detail=practice.day.isoformat())
    await db.commit()
    sent = 0
    for person in people:
        help_items = items_for(person.role, {**counts, ADMIN_INBOX: inbox.get(person.id, 0)})
        if person.id in mailed or (not help_items and not person.wants_summary):
            continue
        admin_share = share if person.role == ADMIN_ROLE else None
        parts = DigestParts(lanes, assigned.get(person.id, 0), help_items, person.wants_summary, admin_share)
        mailing = _mail(db, messenger, practice, person, parts, now=now)
        sent += await mail_before_stopping(mailing, label=f"daily summary for user {person.id}")
    record_activity(db, None, DIGEST_SENT, practice_id=practice.id, detail=practice.day.isoformat())
    await db.commit()
    return sent


async def _assigned_counts(db: AsyncSession, practice_id: str) -> dict[str, int]:
    rows = await db.execute(
        select(Note.assigned_to, func.count())
        .where(
            Note.practice_id == practice_id,
            Note.status.in_(QUEUE_STATUSES),
            Note.assigned_to.is_not(None),
            outside_audits(),
        )
        .group_by(Note.assigned_to)
    )
    return {user_id: count for user_id, count in rows.all()}


async def _recipients(db: AsyncSession, practice_id: str) -> list[Recipient]:
    rows = await db.execute(
        active_members(
            practice_id, User.id, User.email, PracticeMembership.role, User.notify_digest, roles=NOTE_READERS
        ).order_by(User.email)
    )
    return [Recipient(user_id, email, role, bool(wants)) for user_id, email, role, wants in rows.all()]


async def _mail(
    db: AsyncSession,
    messenger: Messenger,
    practice: DigestPractice,
    person: Recipient,
    parts: DigestParts,
    *,
    now: datetime,
) -> int:
    try:
        await messenger.email(person.email, subject=digest_subject(practice, parts), body=digest_text(practice, parts))
    except Unavailable as error:
        logger.warning("daily summary for user %s not sent: %s", person.id, error.message)
        return 0
    if any(item.key == PROVIDER_WAITS for item, _ in parts.help):
        await mark_escalated(db, practice.id, now=now)
    record_mailed(db, DIGEST_MAILED, practice_id=practice.id, detail=practice.day.isoformat(), user_id=person.id)
    await db.commit()
    return 1
