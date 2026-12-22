from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.mail_headers import MailSender
from app.adapters.messenger import Messenger
from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.each import each_apart
from app.core.errors import Invalid, Unavailable
from app.core.roles import ROLE_TITLES
from app.core.security import digest, random_token
from app.models import (
    AddendumRequest,
    Note,
    Practice,
    PracticeMembership,
    Provider,
    ProviderMessage,
    ProviderMessageRequest,
    User,
)
from app.models.review_audit import VIA_ACCOUNT, VIA_LINK
from app.services.audit_guard import requests_outside_audits
from app.services.audit_log import record_activity
from app.services.billing_profile import billing_profile
from app.services.inbox import Notice, notify
from app.services.provider_accounts import signed_in_account
from app.services.provider_channels import EMAIL, contact_for, masked_contact, usable_channel
from app.services.provider_mail import (
    DAILY_SEND,
    Asker,
    Bundle,
    VisitMissing,
    bundle_email,
    bundle_subject,
    bundle_text,
    nudge_email,
    nudge_subject,
    nudge_text,
)
from app.services.provider_missing import MissingItem, MissingKind, by_kind, missing_items, summed_kinds
from app.services.request_activity import ASKED, REMINDER, WITHDRAWN, MessageFacts, message_facts
from app.services.request_askers import asker_of

__all__ = [
    "MESSAGED",
    "MY_NOTES_PATH",
    "Plan",
    "deliver_plan",
    "deliver_safely",
    "lock_provider",
    "plan_for",
    "send_due_messages",
    "send_now",
    "send_now_safely",
]

logger = logging.getLogger("bodha.provider_messages")
MESSAGED = "provider messaged"
PHONE_DIGITS = 10
MY_NOTES_PATH = "/my-notes"
PRACTICE_PARAM = "practice"
REQUESTS_NOTICE = "provider_requests"


@dataclass(frozen=True)
class Plan:
    new: list[AddendumRequest] = field(default_factory=list)
    reminded: list[AddendumRequest] = field(default_factory=list)
    withdrawn: list[AddendumRequest] = field(default_factory=list)

    @property
    def mailed(self) -> list[AddendumRequest]:
        return [*self.new, *self.reminded]


async def lock_provider(db: AsyncSession, provider_id: str) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"provider-mail:{provider_id}", 0))))


async def plan_for(
    db: AsyncSession, provider: Provider, now: datetime, *, due_only: bool, remind_before: datetime | None
) -> Plan:
    requests = (
        await db.scalars(
            select(AddendumRequest)
            .where(
                AddendumRequest.provider_id == provider.id,
                AddendumRequest.practice_id == provider.practice_id,
                AddendumRequest.status.in_(("sent", "cancelled")),
                requests_outside_audits(),
            )
            .order_by(AddendumRequest.created_at)
        )
    ).all()
    facts = await message_facts(db, [request.id for request in requests])
    live = [item for item in requests if item.status == "sent" and item.expires_at > now]
    return Plan(
        new=[item for item in live if item.id not in facts and (not due_only or _due(item, now))],
        reminded=[item for item in live if _remind(facts.get(item.id), remind_before)],
        withdrawn=[item for item in requests if item.status == "cancelled" and _untold(facts.get(item.id))],
    )


async def send_now(db: AsyncSession, messenger: Messenger, provider: Provider, now: datetime) -> None:
    await lock_provider(db, provider.id)
    plan = await plan_for(db, provider, now, due_only=False, remind_before=None)
    await deliver_plan(db, messenger, provider, plan)


async def send_now_safely(db: AsyncSession, messenger: Messenger, provider: Provider, now: datetime) -> int:
    await lock_provider(db, provider.id)
    plan = await plan_for(db, provider, now, due_only=False, remind_before=None)
    return await deliver_safely(db, messenger, provider, plan)


async def send_due_messages(db: AsyncSession, messenger: Messenger, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")

    async def send(practice: tuple[str, str]) -> int:
        practice_id, zone = practice
        local = now.astimezone(zone_named(zone))
        if local.time() < DAILY_SEND:
            return 0
        day_start = datetime.combine(local.date(), time(0), local.tzinfo)
        waiting = await _waiting_providers(db, practice_id, now)

        async def send_one(provider_id: str) -> int:
            return await _send_daily(db, messenger, provider_id, now, day_start)

        return await each_apart(db, waiting, send_one, job="provider messages")

    return await each_apart(db, await _open_practices(db), send, job="provider messages")


async def _send_daily(
    db: AsyncSession, messenger: Messenger, provider_id: str, now: datetime, day_start: datetime
) -> int:
    provider = await db.get_one(Provider, provider_id)
    await lock_provider(db, provider.id)
    plan = await plan_for(db, provider, now, due_only=True, remind_before=day_start)
    return await deliver_safely(db, messenger, provider, plan)


async def _open_practices(db: AsyncSession) -> list[tuple[str, str]]:
    rows = await db.execute(
        select(Practice.id, Practice.time_zone)
        .where(Practice.status.in_(ACTIVE_PRACTICE_STATUSES))
        .order_by(Practice.created_at)
    )
    return [(practice_id, zone) for practice_id, zone in rows.all()]


async def _waiting_providers(db: AsyncSession, practice_id: str, now: datetime) -> list[str]:
    rows = await db.scalars(
        select(AddendumRequest.provider_id)
        .where(
            AddendumRequest.practice_id == practice_id,
            AddendumRequest.status == "sent",
            AddendumRequest.expires_at > now,
        )
        .distinct()
    )
    return sorted(rows.all())


async def deliver_plan(db: AsyncSession, messenger: Messenger, provider: Provider, plan: Plan) -> bool:
    if not plan.mailed:
        return False
    practice = await db.get_one(Practice, provider.practice_id)
    account = await signed_in_account(db, provider)
    token = None if account is not None else random_token()
    message = await _new_message(db, (account, provider), plan, token)
    _link_requests(db, message, plan)
    base = get_settings().app_url
    link = f"{base}{MY_NOTES_PATH}?{PRACTICE_PARAM}={practice.id}" if token is None else f"{base}/respond#{token}"
    bundle = await _bundle(db, practice, provider, plan, link=link)
    sender = MailSender(practice.name, await _reply_to(db, plan.mailed[-1]))
    if account is None:
        await _send_link(messenger, provider, message.channel, bundle, sender)
    else:
        await _send_nudge(messenger, (account, provider), message.channel, bundle, sender)
        await _notify_account(db, account, practice, plan)
    detail = f"{message.kind}: {len(plan.new)} new, {len(plan.reminded)} reminded, {len(plan.withdrawn)} withdrawn"
    record_activity(db, None, MESSAGED, practice_id=practice.id, detail=f"{detail}; {message.via}")
    return True


async def _new_message(
    db: AsyncSession, people: tuple[User | None, Provider], plan: Plan, token: str | None
) -> ProviderMessage:
    account, provider = people
    channel = usable_channel(plan.mailed[-1].channel, name=provider.name, email=provider.email)
    message = ProviderMessage(
        practice_id=provider.practice_id,
        provider_id=provider.id,
        kind=ASKED if plan.new else REMINDER,
        channel=channel,
        via=VIA_LINK if token is not None else VIA_ACCOUNT,
        token_hash=digest(token) if token is not None else None,
        sent_to=masked_contact(account.email if account and channel == EMAIL else contact_for(provider, channel)),
    )
    db.add(message)
    await db.flush()
    return message


async def _send_link(
    messenger: Messenger, provider: Provider, channel: str, bundle: Bundle, sender: MailSender
) -> None:
    if channel == EMAIL:
        subject, body = bundle_subject(bundle), bundle_email(bundle)
        await messenger.email(provider.email or "", subject=subject, body=body, sender=sender)
    else:
        await messenger.sms(provider.phone or "", body=bundle_text(bundle))


async def _send_nudge(
    messenger: Messenger, people: tuple[User, Provider], channel: str, bundle: Bundle, sender: MailSender
) -> None:
    account, provider = people
    if channel == EMAIL:
        await messenger.email(account.email, subject=nudge_subject(bundle), body=nudge_email(bundle), sender=sender)
    else:
        await messenger.sms(provider.phone or "", body=nudge_text(bundle))


async def _notify_account(db: AsyncSession, account: User, practice: Practice, plan: Plan) -> None:
    if not plan.new:
        return
    notes = len({item.note_id for item in plan.mailed})
    notice = Notice(REQUESTS_NOTICE, practice.name, payload={"notes": notes})
    await notify(db, practice.id, [account.id], notice)


async def deliver_safely(db: AsyncSession, messenger: Messenger, provider: Provider, plan: Plan) -> int:
    try:
        sent = await deliver_plan(db, messenger, provider, plan)
    except (Invalid, Unavailable) as error:
        logger.warning("message to provider %s not sent: %s", provider.id, error.message)
        await db.rollback()
        return 0
    await db.commit()
    return int(sent)


def _link_requests(db: AsyncSession, message: ProviderMessage, plan: Plan) -> None:
    roles = [(item, ASKED) for item in plan.new] + [(item, REMINDER) for item in plan.reminded]
    roles += [(item, WITHDRAWN) for item in plan.withdrawn]
    for request, role in roles:
        db.add(
            ProviderMessageRequest(
                practice_id=message.practice_id, message_id=message.id, request_id=request.id, role=role
            )
        )


async def _bundle(db: AsyncSession, practice: Practice, provider: Provider, plan: Plan, *, link: str) -> Bundle:
    zone = zone_named(practice.time_zone)
    phone = billing_profile(practice.setup).phone
    return Bundle(
        practice_name=practice.name,
        provider_name=provider.name,
        askers=await _askers(db, practice.id, [await asker_of(db, item) for item in plan.mailed]),
        notes=len({item.note_id for item in plan.mailed}),
        questions=sum(len(item.questions) for item in plan.mailed),
        deadline=min(item.expires_at for item in plan.mailed).astimezone(zone),
        withdrawn=len(plan.withdrawn),
        reminder=not plan.new,
        contact_phone=_phone(phone),
        link=link,
        visits=await _visits(db, plan.mailed),
    )


async def _visits(db: AsyncSession, requests: Sequence[AddendumRequest]) -> tuple[VisitMissing, ...]:
    by_note: dict[str, list[MissingItem]] = {}
    for request in requests:
        by_note.setdefault(request.note_id, []).extend(await missing_items(db, request))
    by_day: dict[date, list[list[MissingKind]]] = {}
    for note_id, items in by_note.items():
        note = await db.get_one(Note, note_id)
        by_day.setdefault(note.service_date, []).append(by_kind(items))
    return tuple(VisitMissing(day, len(notes), tuple(summed_kinds(notes))) for day, notes in sorted(by_day.items()))


async def _askers(db: AsyncSession, practice_id: str, user_ids: Sequence[str | None]) -> tuple[Asker, ...]:
    wanted = list(dict.fromkeys(user_id for user_id in user_ids if user_id is not None))
    rows = await db.execute(
        select(User.id, User.name, PracticeMembership.role)
        .join(PracticeMembership, PracticeMembership.user_id == User.id)
        .where(PracticeMembership.practice_id == practice_id, User.id.in_(wanted))
    )
    found = {user_id: Asker(name, ROLE_TITLES.get(role, role)) for user_id, name, role in rows.all()}
    return tuple(found[user_id] for user_id in wanted if user_id in found)


async def _reply_to(db: AsyncSession, request: AddendumRequest) -> str | None:
    asker = await asker_of(db, request)
    return await db.scalar(select(User.email).where(User.id == asker)) if asker else None


def _due(request: AddendumRequest, now: datetime) -> bool:
    return (request.notify_at or request.created_at) <= now


def _remind(facts: MessageFacts | None, before: datetime | None) -> bool:
    return before is not None and facts is not None and facts.last_sent is not None and facts.last_sent < before


def _untold(facts: MessageFacts | None) -> bool:
    return facts is not None and facts.first_sent is not None and not facts.withdrawn_told


def _phone(digits: str | None) -> str | None:
    if not digits or len(digits) != PHONE_DIGITS:
        return None
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
