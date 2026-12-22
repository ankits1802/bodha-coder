from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.calendar import zone_named
from app.core.deps import Actor
from app.core.each import each_apart
from app.core.errors import Conflict, NotFound
from app.models import AddendumRequest, Note, Provider, utcnow
from app.services.audit_guard import requests_outside_audits
from app.services.audit_log import record_access, record_activity
from app.services.compliance_clearance import return_unanswered
from app.services.compliance_queries import refuse_request_manager
from app.services.inbox import Notice, notify
from app.services.level_followups import on_level_closed
from app.services.placement import refresh_placement
from app.services.provider_messages import Plan, deliver_plan, lock_provider, plan_for
from app.services.provider_session import drop_closed_drafts
from app.services.request_activity import REMIND_GAP, MessageFacts, message_facts, remind_after
from app.services.request_askers import asker_of
from app.services.request_updates import EXPIRED_UPDATE, tell_senders
from app.services.review_actions import note_for

__all__ = [
    "EXPIRED",
    "EXTENSION",
    "NO_OPEN_REQUEST",
    "ONE_EXTENSION",
    "REMINDED",
    "REMINDED_RECENTLY",
    "Reminded",
    "RemindedNotes",
    "expire_requests",
    "open_request_of",
    "remind",
    "remind_many",
]

BATCH = 100
OPEN = "sent"
EXPIRED = "request_expired"
EXTENSION = timedelta(hours=48)
NO_OPEN_REQUEST = "no open request for this note"
ONE_EXTENSION = "the deadline was already extended once"
REMINDED = "reminded provider"
REMINDED_RECENTLY = "The provider was emailed on {at}; remind again after {after}"


@dataclass(frozen=True)
class Reminded:
    expires_at: datetime
    extended: bool
    remind_after: datetime


@dataclass(frozen=True)
class RemindedNotes:
    reminded: list[str]
    skipped: list[str]


async def expire_requests(db: AsyncSession, messenger: Messenger) -> int:
    lapsed = (AddendumRequest.status == OPEN, AddendumRequest.expires_at <= utcnow())
    due = list(await db.scalars(select(AddendumRequest.id).where(*lapsed).limit(BATCH)))
    expired: list[str] = []

    async def expire(request_id: str) -> int:
        query = select(AddendumRequest).where(AddendumRequest.id == request_id, *lapsed)
        request = await db.scalar(query.with_for_update(skip_locked=True))
        if request is None:
            return 0
        await _expire(db, request)
        await db.commit()
        expired.append(request_id)
        return 1

    try:
        return await each_apart(db, due, expire, job="expired requests")
    finally:
        await drop_closed_drafts(db)
        await db.commit()
        rows = await db.scalars(select(AddendumRequest).where(AddendumRequest.id.in_(expired)))
        await tell_senders(db, messenger, rows.all(), EXPIRED_UPDATE)


async def _expire(db: AsyncSession, request: AddendumRequest) -> None:
    request.status = "expired"
    await db.flush()
    note = await db.get_one(Note, request.note_id)
    await return_unanswered(db, note, request)
    await refresh_placement(db, note)
    await on_level_closed(db, request)
    record_activity(db, None, "provider request expired", practice_id=request.practice_id, detail=request.note_id)
    expired = Notice(EXPIRED, note_id=request.note_id, payload={"purpose": request.purpose})
    asker = await asker_of(db, request)
    await notify(db, request.practice_id, [asker] if asker else [], expired)


async def open_request_of(db: AsyncSession, note: Note, request_id: str | None = None) -> AddendumRequest:
    request = await _first_open(db, note, request_id)
    if request is None:
        raise NotFound(NO_OPEN_REQUEST)
    return request


async def remind(
    db: AsyncSession, messenger: Messenger, actor: Actor, note_id: str, *, extend: bool, request_id: str | None = None
) -> Reminded:
    note = await note_for(db, actor, note_id)
    request = await open_request_of(db, note, request_id)
    await refuse_request_manager(db, actor, request)
    provider = await db.get_one(Provider, request.provider_id)
    await lock_provider(db, provider.id)
    now = utcnow()
    await _refuse_early(db, request, now, zone_named(actor.own_practice.time_zone))
    if extend:
        _extend(request, now)
    await _deliver_reminders(db, messenger, provider, [request], now)
    detail = "extended by 48 hours" if extend else None
    record_access(db, actor, REMINDED, note_id=note.id, detail=detail)
    await db.commit()
    return Reminded(request.expires_at, request.extended_at is not None, now + REMIND_GAP)


async def remind_many(db: AsyncSession, messenger: Messenger, actor: Actor, note_ids: Sequence[str]) -> RemindedNotes:
    chosen = list(dict.fromkeys(note_ids))
    waiting = await _waiting_requests(db, actor, chosen)
    reminded: set[str] = set()
    for provider_id in sorted({request.provider_id for request in waiting}):
        mine = [request.id for request in waiting if request.provider_id == provider_id]
        reminded |= await _remind_provider(db, messenger, actor, provider_id, mine)
    return RemindedNotes(
        reminded=[note_id for note_id in chosen if note_id in reminded],
        skipped=[note_id for note_id in chosen if note_id not in reminded],
    )


async def _first_open(db: AsyncSession, note: Note, request_id: str | None = None) -> AddendumRequest | None:
    query = select(AddendumRequest).where(
        AddendumRequest.note_id == note.id, AddendumRequest.status == OPEN, requests_outside_audits()
    )
    if request_id is not None:
        query = query.where(AddendumRequest.id == request_id)
    return await db.scalar(query.order_by(AddendumRequest.created_at).limit(1))


async def _waiting_requests(db: AsyncSession, actor: Actor, note_ids: list[str]) -> list[AddendumRequest]:
    waiting = []
    for note_id in note_ids:
        request = await _first_open(db, await note_for(db, actor, note_id))
        if request is not None:
            await refuse_request_manager(db, actor, request)
            waiting.append(request)
    return waiting


async def _remind_provider(
    db: AsyncSession, messenger: Messenger, actor: Actor, provider_id: str, request_ids: list[str]
) -> set[str]:
    provider = await db.get_one(Provider, provider_id)
    await lock_provider(db, provider.id)
    now = utcnow()
    still_open = select(AddendumRequest).where(
        AddendumRequest.id.in_(request_ids), AddendumRequest.status == OPEN, AddendumRequest.expires_at > now
    )
    requests = list(await db.scalars(still_open.execution_options(populate_existing=True)))
    facts = await message_facts(db, [request.id for request in requests])
    due = [request for request in requests if _remind_from(facts.get(request.id), now) is None]
    if due:
        await _deliver_reminders(db, messenger, provider, due, now)
    for request in due:
        record_access(db, actor, REMINDED, note_id=request.note_id)
    await db.commit()
    return {request.note_id for request in due}


async def _deliver_reminders(
    db: AsyncSession, messenger: Messenger, provider: Provider, requests: list[AddendumRequest], now: datetime
) -> None:
    plan = await plan_for(db, provider, now, due_only=False, remind_before=None)
    target = [request for request in requests if request not in plan.new]
    await deliver_plan(db, messenger, provider, Plan(plan.new, target, plan.withdrawn))


def _remind_from(facts: MessageFacts | None, now: datetime) -> datetime | None:
    after = remind_after(facts)
    return after if after is not None and after > now else None


async def _refuse_early(db: AsyncSession, request: AddendumRequest, now: datetime, zone: ZoneInfo) -> None:
    after = _remind_from((await message_facts(db, [request.id])).get(request.id), now)
    if after is None:
        return
    before = after - REMIND_GAP
    raise Conflict(REMINDED_RECENTLY.format(at=_moment(before, zone), after=_moment(after, zone)))


def _extend(request: AddendumRequest, now: datetime) -> None:
    if request.extended_at is not None:
        raise Conflict(ONE_EXTENSION)
    request.expires_at, request.extended_at = request.expires_at + EXTENSION, now


def _moment(moment: datetime, zone: ZoneInfo) -> str:
    local = moment.astimezone(zone)
    return f"{local.day} {local:%b %Y}, {local:%H:%M}"
