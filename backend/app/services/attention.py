from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plurals import counted
from app.core.roles import STAFF_ROLES
from app.models import AddendumRequest, EhrPullRun, InboxItem, IntakeMessage, Note, PracticeMembership, UserToken
from app.models.review_rounds import BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_guard import outside_audits, requests_outside_audits
from app.services.audit_log import record_activity
from app.services.auth import INVITE_PURPOSE
from app.services.copied_text import count_new_patterns
from app.services.memberships import INVITED
from app.services.outside_ai_report import count_new_outside_ai
from app.services.round_members import samples_to_check
from app.services.worklists import LONG_WAIT, LONG_WAIT_VIEW, QUEUE_STATUSES, asked_and_open, long_wait_count

__all__ = [
    "ADMIN_INBOX",
    "ADMIN_INBOX_KINDS",
    "COPIED_TEXT",
    "ATTENTION_ITEMS",
    "OUTSIDE_AI",
    "ESCALATE_AFTER",
    "ESCALATED",
    "EXPIRED_INVITES",
    "PROVIDER_WAITS",
    "ROLE_ITEMS",
    "SAMPLE_ITEMS",
    "AttentionItem",
    "items_for",
    "mark_escalated",
    "practice_attention",
    "unread_admin_inbox",
]

ESCALATE_AFTER = LONG_WAIT
LOOKBACK = timedelta(hours=24)
DUE_WITHIN = timedelta(hours=24)
ESCALATED = "provider requests escalated"
ADMIN_INBOX_KINDS = ("payment_failed", "plan_ending", "claim_rejected", "join_requested")
PROVIDER_WAITS = "provider_waits"
SAMPLE_ITEMS = {LEVEL_CORRECT: "samples_level_correct", BILLED_LOWER: "samples_billed_lower"}
EXPIRED = "expired_requests"
UNASSIGNED_DUE = "unassigned_due"
FAILED_READS = "failed_reads"
COMPLIANCE_OVERDUE = "compliance_overdue"
COPIED_TEXT = "copied_text"
OUTSIDE_AI = "outside_ai"
REFUSED_INTAKE = "refused_intake"
EHR_FAILED = "ehr_failed"
EXPIRED_INVITES = "expired_invites"
ADMIN_INBOX = "admin_inbox"
LONG_WAIT_PATH = urlencode(
    {"lane": LONG_WAIT_VIEW.lane, "reason": LONG_WAIT_VIEW.reason, "long_wait": int(LONG_WAIT_VIEW.long_wait)}
)


@dataclass(frozen=True)
class AttentionItem:
    key: str
    label: str
    path: str


ATTENTION_ITEMS: tuple[AttentionItem, ...] = (
    AttentionItem(PROVIDER_WAITS, "Notes waiting on providers more than 2 days", f"/queue?{LONG_WAIT_PATH}"),
    AttentionItem(EXPIRED, "Provider requests that expired in the last day", "/inbox"),
    AttentionItem(UNASSIGNED_DUE, "Notes due within 24 hours with no one assigned", "/queue?assigned=none&sort=due"),
    AttentionItem(SAMPLE_ITEMS[LEVEL_CORRECT], "Level correct samples to check", f"/queue?group={LEVEL_CORRECT}"),
    AttentionItem(SAMPLE_ITEMS[BILLED_LOWER], "Billed lower samples to check", f"/queue?group={BILLED_LOWER}"),
    AttentionItem(FAILED_READS, "Notes Bodha could not read", "/queue"),
    AttentionItem(COMPLIANCE_OVERDUE, "Compliance cases past their due time", "/compliance"),
    AttentionItem(COPIED_TEXT, "New copied-text patterns in the last day", "/compliance"),
    AttentionItem(OUTSIDE_AI, "Notes with signs of an outside AI tool in the last day", "/compliance"),
    AttentionItem(REFUSED_INTAKE, "Emailed notes refused in the last day", "/settings/setup"),
    AttentionItem(EHR_FAILED, "EHR pulls that failed in the last day", "/settings/setup"),
    AttentionItem(EXPIRED_INVITES, "Invites that expired before the person joined", "/settings/team"),
    AttentionItem(ADMIN_INBOX, "Payment, plan, rejected claim and join notices in your Inbox", "/inbox"),
)
ROLE_ITEMS: Mapping[str, tuple[str, ...]] = {
    "admin": tuple(item.key for item in ATTENTION_ITEMS),
    "compliance": (COMPLIANCE_OVERDUE, COPIED_TEXT, OUTSIDE_AI),
}


def items_for(role: str, counts: Mapping[str, int]) -> list[tuple[AttentionItem, int]]:
    wanted = ROLE_ITEMS.get(role, ())
    return [(item, counts[item.key]) for item in ATTENTION_ITEMS if item.key in wanted and counts.get(item.key, 0) > 0]


async def practice_attention(db: AsyncSession, practice_id: str, *, now: datetime) -> dict[str, int]:
    samples = await samples_to_check(db, practice_id)
    return {
        PROVIDER_WAITS: await long_wait_count(db, practice_id, now=now),
        **{key: samples[group] for group, key in SAMPLE_ITEMS.items()},
        EXPIRED: await _count(db, AddendumRequest, _expired(practice_id, now)),
        UNASSIGNED_DUE: await _count(db, Note, _unassigned_due(practice_id, now)),
        FAILED_READS: await _count(
            db, Note, (Note.practice_id == practice_id, Note.status == "failed", outside_audits())
        ),
        COMPLIANCE_OVERDUE: await _count(db, Note, _compliance_overdue(practice_id, now)),
        COPIED_TEXT: await count_new_patterns(db, practice_id, since=now - LOOKBACK),
        OUTSIDE_AI: await count_new_outside_ai(db, practice_id, since=now - LOOKBACK),
        REFUSED_INTAKE: await _count(db, IntakeMessage, _refused_intake(practice_id, now)),
        EHR_FAILED: await _count(db, EhrPullRun, _failed_pulls(practice_id, now)),
        EXPIRED_INVITES: await _count(db, PracticeMembership, _expired_invites(practice_id, now)),
    }


async def unread_admin_inbox(db: AsyncSession, practice_id: str, user_ids: Iterable[str]) -> dict[str, int]:
    wanted = list(user_ids)
    if not wanted:
        return {}
    rows = await db.execute(
        select(InboxItem.user_id, func.count())
        .where(
            InboxItem.practice_id == practice_id,
            InboxItem.user_id.in_(wanted),
            InboxItem.kind.in_(ADMIN_INBOX_KINDS),
            InboxItem.read_at.is_(None),
        )
        .group_by(InboxItem.user_id)
    )
    return {user_id: count for user_id, count in rows.all()}


async def mark_escalated(db: AsyncSession, practice_id: str, *, now: datetime) -> int:
    marked = await db.execute(
        update(AddendumRequest)
        .where(*_unanswered(practice_id, now), AddendumRequest.escalated_at.is_(None))
        .values(escalated_at=now)
        .returning(AddendumRequest.id)
    )
    count = len(marked.all())
    if count:
        record_activity(db, None, ESCALATED, practice_id=practice_id, detail=counted(count, "request"))
    return count


async def _count(db: AsyncSession, table: type, conditions: Iterable[ColumnElement[bool]]) -> int:
    found = await db.scalar(select(func.count()).select_from(table).where(*conditions))
    return found or 0


def _unanswered(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AddendumRequest.practice_id == practice_id,
        requests_outside_audits(),
        *asked_and_open(now - ESCALATE_AFTER, now),
    )


def _expired(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AddendumRequest.practice_id == practice_id,
        AddendumRequest.status == "expired",
        AddendumRequest.expires_at > now - LOOKBACK,
        AddendumRequest.expires_at <= now,
    )


def _unassigned_due(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        Note.practice_id == practice_id,
        Note.status.in_(QUEUE_STATUSES),
        Note.assigned_to.is_(None),
        Note.due_at <= now + DUE_WITHIN,
        or_(Note.lane.is_(None), Note.lane != "provider"),
        outside_audits(),
    )


def _compliance_overdue(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        Note.practice_id == practice_id,
        Note.status.in_(QUEUE_STATUSES),
        Note.lane == "compliance",
        Note.due_at < now,
        outside_audits(),
    )


def _refused_intake(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        IntakeMessage.practice_id == practice_id,
        IntakeMessage.outcome == "refused",
        IntakeMessage.received_at >= now - LOOKBACK,
    )


def _failed_pulls(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        EhrPullRun.practice_id == practice_id,
        EhrPullRun.outcome == "failed",
        EhrPullRun.created_at >= now - LOOKBACK,
    )


def _expired_invites(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    latest_invite = (
        select(func.max(UserToken.expires_at))
        .where(
            UserToken.user_id == PracticeMembership.user_id,
            UserToken.purpose == INVITE_PURPOSE,
            UserToken.used_at.is_(None),
            or_(UserToken.practice_id.is_(None), UserToken.practice_id == PracticeMembership.practice_id),
        )
        .correlate(PracticeMembership)
        .scalar_subquery()
    )
    return (
        PracticeMembership.practice_id == practice_id,
        PracticeMembership.status == INVITED,
        PracticeMembership.role.in_(STAFF_ROLES),
        PracticeMembership.ended_at.is_(None),
        latest_invite <= now,
    )
