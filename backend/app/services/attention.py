from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import STAFF_ROLES
from app.models import AddendumRequest, EhrPullRun, InboxItem, IntakeMessage, Note, PracticeMembership, UserToken
from app.services.audit_log import record_activity
from app.services.auth import INVITE_PURPOSE
from app.services.copied_text import count_new_patterns
from app.services.memberships import INVITED
from app.services.outside_ai_report import count_new_outside_ai
from app.services.worklists import QUEUE_STATUSES

__all__ = [
    "ADMIN_INBOX",
    "ADMIN_INBOX_KINDS",
    "COPIED_TEXT",
    "ATTENTION_ITEMS",
    "OUTSIDE_AI",
    "ESCALATE_AFTER",
    "ESCALATED",
    "EXPIRED_INVITES",
    "ROLE_ITEMS",
    "UNANSWERED",
    "AttentionItem",
    "items_for",
    "mark_escalated",
    "practice_attention",
    "unread_admin_inbox",
]

ESCALATE_AFTER = timedelta(hours=48)
LOOKBACK = timedelta(hours=24)
DUE_WITHIN = timedelta(hours=24)
ESCALATED = "provider requests escalated"
ADMIN_INBOX_KINDS = ("payment_failed", "plan_ending", "claim_rejected", "join_requested")
UNANSWERED = "unanswered_requests"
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


@dataclass(frozen=True)
class AttentionItem:
    key: str
    label: str
    path: str


ATTENTION_ITEMS: tuple[AttentionItem, ...] = (
    AttentionItem(UNANSWERED, "Provider questions with no answer after 48 hours", "/queue?lane=provider"),
    AttentionItem(EXPIRED, "Provider requests that expired in the last day", "/inbox"),
    AttentionItem(UNASSIGNED_DUE, "Notes due within 24 hours with no one assigned", "/queue?assigned=none&sort=due"),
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
    return {
        UNANSWERED: await _count(db, AddendumRequest, _unanswered(practice_id, now)),
        EXPIRED: await _count(db, AddendumRequest, _expired(practice_id, now)),
        UNASSIGNED_DUE: await _count(db, Note, _unassigned_due(practice_id, now)),
        FAILED_READS: await _count(db, Note, (Note.practice_id == practice_id, Note.status == "failed")),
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
        record_activity(db, None, ESCALATED, practice_id=practice_id, detail=f"{count} requests")
    return count


async def _count(db: AsyncSession, table: type, conditions: Iterable[ColumnElement[bool]]) -> int:
    found = await db.scalar(select(func.count()).select_from(table).where(*conditions))
    return found or 0


def _unanswered(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AddendumRequest.practice_id == practice_id,
        AddendumRequest.status == "sent",
        func.coalesce(AddendumRequest.notify_at, AddendumRequest.created_at) <= now - ESCALATE_AFTER,
        AddendumRequest.expires_at > now,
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
    )


def _compliance_overdue(practice_id: str, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        Note.practice_id == practice_id,
        Note.status.in_(QUEUE_STATUSES),
        Note.lane == "compliance",
        Note.due_at < now,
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
        .where(UserToken.user_id == PracticeMembership.user_id, UserToken.purpose == INVITE_PURPOSE)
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
