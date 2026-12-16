from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.mail_headers import MailSender
from app.adapters.messenger import Messenger
from app.core.config import get_settings
from app.core.deps import PROVIDER_SESSION_LIMIT, Client, ProviderActor, provider_works_at
from app.core.errors import Conflict, NotFound, Unauthorized
from app.core.security import digest, issue_token, random_code, same_digest
from app.models import (
    QUESTIONS_PURPOSE,
    AddendumRequest,
    Note,
    Practice,
    Provider,
    ProviderMessage,
    ProviderMessageRequest,
    utcnow,
)
from app.services.audit_guard import outside_audits, requests_outside_audits
from app.services.audit_log import record_provider_access
from app.services.provider_channels import EMAIL, contact_for, usable_channel
from app.services.provider_devices import DEVICE_USED, remember_device, remembered
from app.services.provider_mail import code_email
from app.services.rate_limits import PROVIDER_CODE_PER_PROVIDER, hit
from app.services.request_activity import MAILED_ROLES

__all__ = [
    "CLOSED_LINK",
    "CODE_ACCEPTED",
    "CODE_MINUTES",
    "CODE_REFUSED",
    "INVALID_LINK",
    "LINK_OPENED",
    "MAX_CODE_ATTEMPTS",
    "SESSION_LIMIT",
    "ClosedRequest",
    "LinkState",
    "Verified",
    "is_open",
    "issue_provider_token",
    "link_requests",
    "open_link",
    "open_requests",
    "send_code",
    "verify_code",
    "waiting_requests",
]

CODE_MINUTES = 10
MAX_CODE_ATTEMPTS = 5
SESSION_LIMIT = PROVIDER_SESSION_LIMIT
SESSION_ENDED = "verification expired"
CODE_ACCEPTED = "verified code"
CODE_REFUSED = "code not accepted"
LINK_OPENED = "opened request link"
INVALID_LINK = "this link is not valid"
CLOSED_LINK = "this request is closed"
READ_AGAIN_STATUSES = ("queued", "reading", "ready", "failed")


@dataclass(frozen=True)
class ClosedRequest:
    status: str
    at: datetime | None


@dataclass(frozen=True)
class LinkState:
    practice_name: str
    provider_name: str
    open_requests: int
    closed: list[ClosedRequest]
    can_verify: bool
    provider_token: str | None


@dataclass(frozen=True)
class Verified:
    provider_token: str
    device_token: str | None


def is_open(request: AddendumRequest, now: datetime) -> bool:
    return request.status == "sent" and request.expires_at > now


def issue_provider_token(actor: ProviderActor) -> str:
    left = actor.verified_at + SESSION_LIMIT - utcnow()
    minutes = min(get_settings().provider_session_minutes, int(left.total_seconds() // 60))
    if minutes < 1:
        raise Unauthorized(SESSION_ENDED)
    claims = {"prc": actor.practice_id, "lnk": actor.link_id, "ath": int(actor.verified_at.timestamp())}
    return issue_token("provider", actor.provider_id, minutes, **claims)


async def link_requests(db: AsyncSession, message_id: str) -> list[AddendumRequest]:
    rows = await db.scalars(
        select(AddendumRequest)
        .join(ProviderMessageRequest, ProviderMessageRequest.request_id == AddendumRequest.id)
        .where(
            ProviderMessageRequest.message_id == message_id,
            ProviderMessageRequest.role.in_(MAILED_ROLES),
            requests_outside_audits(),
        )
        .order_by(AddendumRequest.created_at)
    )
    return list(rows.all())


async def open_requests(db: AsyncSession, provider_id: str, practice_id: str, now: datetime) -> list[AddendumRequest]:
    rows = await db.scalars(
        select(AddendumRequest)
        .where(
            AddendumRequest.provider_id == provider_id,
            AddendumRequest.practice_id == practice_id,
            AddendumRequest.status == "sent",
            AddendumRequest.expires_at > now,
            requests_outside_audits(),
        )
        .order_by(AddendumRequest.created_at)
    )
    return list(rows.all())


async def waiting_requests(db: AsyncSession, provider_id: str, practice_id: str) -> list[AddendumRequest]:
    rows = await db.scalars(
        select(AddendumRequest)
        .join(Note, Note.id == AddendumRequest.note_id)
        .where(
            AddendumRequest.provider_id == provider_id,
            AddendumRequest.practice_id == practice_id,
            AddendumRequest.status == "answered",
            AddendumRequest.purpose == QUESTIONS_PURPOSE,
            Note.status.in_(READ_AGAIN_STATUSES),
            outside_audits(),
        )
        .order_by(AddendumRequest.answered_at)
    )
    return list(rows.all())


async def open_link(db: AsyncSession, token: str, device_token: str | None, client: Client) -> LinkState:
    message, requests = await _link(db, token)
    provider = await db.get_one(Provider, message.provider_id)
    practice = await db.get_one(Practice, message.practice_id)
    now, actor = utcnow(), _actor(message, client)
    _mark_opened(db, actor, provider, requests, now)
    verifiable = _verifiable(requests, now)
    device = await remembered(db, device_token, provider) if verifiable else None
    provider_token = None
    if device is not None:
        await _record_verified(db, actor, provider, now, DEVICE_USED)
        provider_token = issue_provider_token(actor)
    await db.commit()
    return LinkState(
        practice_name=practice.name,
        provider_name=f"{provider.name}, {provider.credential}",
        open_requests=len(await open_requests(db, provider.id, practice.id, now)) if verifiable else 0,
        closed=[_closed(item) for item in requests if not is_open(item, now)],
        can_verify=verifiable,
        provider_token=provider_token,
    )


async def send_code(db: AsyncSession, messenger: Messenger, token: str) -> str:
    message, requests = await _link(db, token)
    if not _verifiable(requests, utcnow()):
        raise Conflict(CLOSED_LINK)
    await hit(db, PROVIDER_CODE_PER_PROVIDER, message.provider_id)
    provider = await db.get_one(Provider, message.provider_id)
    practice = await db.get_one(Practice, message.practice_id)
    code = random_code()
    message.code_hash, message.code_expires_at, message.code_attempts = (
        digest(code),
        utcnow() + timedelta(minutes=CODE_MINUTES),
        0,
    )
    channel = usable_channel(message.channel, name=provider.name, email=provider.email)
    subject, body = code_email(code, CODE_MINUTES)
    if channel == EMAIL:
        await messenger.email(provider.email or "", subject=subject, body=body, sender=MailSender(practice.name))
    else:
        await messenger.sms(provider.phone or "", body=body)
    await db.commit()
    return _masked(contact_for(provider, channel))


async def verify_code(db: AsyncSession, token: str, code: str, client: Client, *, remember: bool) -> Verified:
    message, requests = await _link(db, token, locked=True)
    now = utcnow()
    if not _verifiable(requests, now):
        raise Conflict(CLOSED_LINK)
    provider = await db.get_one(Provider, message.provider_id)
    actor = _actor(message, client)
    refusal = _code_refusal(message, code, now)
    if refusal is not None:
        record_provider_access(db, actor, provider.name, CODE_REFUSED, note_id=None)
        await db.commit()
        raise Unauthorized(refusal)
    message.code_hash = None
    await _record_verified(db, actor, provider, now, CODE_ACCEPTED)
    device_token = await remember_device(db, actor, provider) if remember else None
    await db.commit()
    return Verified(issue_provider_token(actor), device_token)


def _code_refusal(message: ProviderMessage, code: str, now: datetime) -> str | None:
    if message.code_attempts >= MAX_CODE_ATTEMPTS or message.code_expires_at is None or message.code_expires_at < now:
        return "ask for a new code"
    message.code_attempts += 1
    if not same_digest(code.strip(), message.code_hash):
        return "that code is not correct"
    return None


async def _link(db: AsyncSession, token: str, *, locked: bool = False) -> tuple[ProviderMessage, list[AddendumRequest]]:
    query = select(ProviderMessage).where(ProviderMessage.token_hash == digest(token))
    message = await db.scalar(query.with_for_update() if locked else query)
    if message is None or not await provider_works_at(db, message.provider_id, message.practice_id):
        raise NotFound(INVALID_LINK)
    return message, await link_requests(db, message.id)


def _actor(message: ProviderMessage, client: Client) -> ProviderActor:
    return ProviderActor(message.provider_id, message.practice_id, message.id, client.ip, client.agent, utcnow())


def _verifiable(requests: Sequence[AddendumRequest], now: datetime) -> bool:
    return any(is_open(item, now) or item.status == "answered" for item in requests)


def _mark_opened(
    db: AsyncSession, actor: ProviderActor, provider: Provider, requests: Sequence[AddendumRequest], now: datetime
) -> None:
    for request in requests:
        if request.link_opened_at is None and is_open(request, now):
            request.link_opened_at = now
            record_provider_access(db, actor, provider.name, LINK_OPENED, note_id=request.note_id)


async def _record_verified(
    db: AsyncSession, actor: ProviderActor, provider: Provider, now: datetime, action: str
) -> None:
    for request in await open_requests(db, provider.id, actor.practice_id, now):
        request.verified_at = request.verified_at or now
        record_provider_access(db, actor, provider.name, action, note_id=request.note_id)


def _closed(request: AddendumRequest) -> ClosedRequest:
    if request.status == "answered":
        return ClosedRequest("answered", request.answered_at)
    if request.status == "cancelled":
        return ClosedRequest("cancelled", request.cancelled_at)
    return ClosedRequest("expired", request.expires_at)


def _masked(destination: str | None) -> str:
    value = destination or ""
    return value[:2] + "•" * max(len(value) - 4, 3) + value[-2:]
