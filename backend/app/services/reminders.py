from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.calendar import zone_named
from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import AddendumRequest, Note, Provider, utcnow
from app.services.audit_log import record_access, record_activity
from app.services.compliance_queries import refuse_request_manager
from app.services.inbox import Notice, notify
from app.services.level_followups import on_level_expired
from app.services.placement import refresh_placement
from app.services.provider_messages import Plan, deliver_plan, lock_provider, plan_for
from app.services.provider_session import drop_closed_drafts
from app.services.request_activity import REMIND_GAP, message_facts, remind_after
from app.services.request_updates import EXPIRED_UPDATE, tell_senders
from app.services.review_actions import note_for

__all__ = [
    "EXPIRED",
    "EXTENSION",
    "ONE_EXTENSION",
    "REMINDED_RECENTLY",
    "Reminded",
    "expire_requests",
    "open_request_of",
    "remind",
]

BATCH = 100
EXPIRED = "request_expired"
EXTENSION = timedelta(hours=48)
ONE_EXTENSION = "the deadline was already extended once"
REMINDED_RECENTLY = "The provider was emailed on {at}; remind again after {after}"


@dataclass(frozen=True)
class Reminded:
    expires_at: datetime
    extended: bool
    remind_after: datetime


async def expire_requests(db: AsyncSession, messenger: Messenger) -> int:
    lapsed = (
        await db.scalars(
            select(AddendumRequest)
            .where(AddendumRequest.status == "sent", AddendumRequest.expires_at <= utcnow())
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for request in lapsed:
        request.status = "expired"
        await db.flush()
        await refresh_placement(db, await db.get_one(Note, request.note_id))
        await on_level_expired(db, request)
        record_activity(db, None, "provider request expired", practice_id=request.practice_id, detail=request.note_id)
        expired = Notice(EXPIRED, note_id=request.note_id, payload={"purpose": request.purpose})
        await notify(db, request.practice_id, [request.sent_by], expired)
    await drop_closed_drafts(db)
    await db.commit()
    await tell_senders(db, messenger, lapsed, EXPIRED_UPDATE)
    return len(lapsed)


async def open_request_of(db: AsyncSession, note: Note, request_id: str | None = None) -> AddendumRequest:
    query = select(AddendumRequest).where(AddendumRequest.note_id == note.id, AddendumRequest.status == "sent")
    if request_id is not None:
        query = query.where(AddendumRequest.id == request_id)
    request = await db.scalar(query.order_by(AddendumRequest.created_at).limit(1))
    if request is None:
        raise NotFound("no open request for this note")
    return request


async def remind(
    db: AsyncSession, messenger: Messenger, actor: Actor, note_id: str, *, extend: bool, request_id: str | None = None
) -> Reminded:
    note = await note_for(db, actor, note_id)
    request = await open_request_of(db, note, request_id)
    refuse_request_manager(actor, request)
    provider = await db.get_one(Provider, request.provider_id)
    await lock_provider(db, provider.id)
    now = utcnow()
    await _refuse_early(db, request, now, zone_named(actor.own_practice.time_zone))
    if extend:
        _extend(request, now)
    plan = await plan_for(db, provider, now, due_only=False, remind_before=None)
    target = [] if request in plan.new else [request]
    await deliver_plan(db, messenger, provider, Plan(plan.new, target, plan.withdrawn))
    detail = "extended by 48 hours" if extend else None
    record_access(db, actor, "reminded provider", note_id=note.id, detail=detail)
    await db.commit()
    return Reminded(request.expires_at, request.extended_at is not None, now + REMIND_GAP)


async def _refuse_early(db: AsyncSession, request: AddendumRequest, now: datetime, zone: ZoneInfo) -> None:
    after = remind_after((await message_facts(db, [request.id])).get(request.id))
    if after is None or after <= now:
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
