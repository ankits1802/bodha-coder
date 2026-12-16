from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import PRACTICE_REALM, PracticeMembership, Provider, User, utcnow
from app.models.accounts import PROVIDER_ROLE
from app.services.account_lookup import account_by_email, email_in_use, hold_email, normal_email
from app.services.audit_log import record_access, record_activity
from app.services.memberships import ACTIVE, ACTIVE_MEMBER, INVITED, LIVE, invite_to, membership_in, retire_legacy_link
from app.services.rate_limits import hit_team_email
from app.services.team import EMAIL_TAKEN, NOT_JOINED, Member, reset_two_step, tell_newcomer
from app.services.user_sessions import end_practice_sessions

__all__ = [
    "ALREADY_SIGNS_IN",
    "SIGN_IN_ENDED",
    "SIGN_IN_INVITED",
    "SIGN_IN_RESENT",
    "TEAM_EMAIL",
    "end_provider_sign_in",
    "invite_provider",
    "live_provider_membership",
    "other_sign_in_emails",
    "provider_sign_ins",
    "remove_provider_sign_in",
    "resend_provider_invite",
    "reset_provider_two_step",
    "signed_in_account",
]

SIGN_IN_INVITED = "provider invited to sign in"
SIGN_IN_RESENT = "provider sign-in invite resent"
SIGN_IN_ENDED = "provider sign-in ended"
TWO_STEP_RESET = "provider two-step reset"
ALREADY_SIGNS_IN = "this provider already has a sign-in"
TEAM_EMAIL = "this email already signs in to this practice"
NO_EMAIL = "add the provider's email first"
INACTIVE = "make the provider active first"
NOT_PENDING = "only pending invitations can be resent"
NO_SIGN_IN = "this provider has no sign-in"
NOT_FOUND = "provider not found"


async def provider_sign_ins(db: AsyncSession, practice_id: str) -> dict[str, str]:
    rows = await db.execute(
        select(PracticeMembership.provider_id, PracticeMembership.status).where(
            PracticeMembership.practice_id == practice_id, PracticeMembership.provider_id.is_not(None), LIVE
        )
    )
    return {provider_id: status for provider_id, status in rows.tuples() if provider_id is not None}


async def other_sign_in_emails(db: AsyncSession, providers: Sequence[Provider]) -> dict[str, str]:
    listed = {provider.id: provider for provider in providers}
    if not listed:
        return {}
    rows = await db.execute(
        select(PracticeMembership.provider_id, User.email)
        .join(User, User.id == PracticeMembership.user_id)
        .where(PracticeMembership.provider_id.in_(list(listed)), LIVE)
    )
    return {
        provider_id: email
        for provider_id, email in rows.tuples()
        if provider_id in listed and normal_email(listed[provider_id].email or "") != normal_email(email)
    }


async def signed_in_account(db: AsyncSession, provider: Provider) -> User | None:
    return await db.scalar(
        select(User)
        .join(PracticeMembership, PracticeMembership.user_id == User.id)
        .where(
            PracticeMembership.provider_id == provider.id,
            PracticeMembership.practice_id == provider.practice_id,
            *ACTIVE_MEMBER,
            User.status == ACTIVE,
        )
    )


async def live_provider_membership(db: AsyncSession, provider_id: str) -> PracticeMembership | None:
    return await db.scalar(
        select(PracticeMembership).where(PracticeMembership.provider_id == provider_id, LIVE).with_for_update()
    )


async def invite_provider(db: AsyncSession, messenger: Messenger, actor: Actor, provider_id: str) -> User:
    await _count_email(db, actor, provider_id)
    provider = await _provider(db, actor, provider_id)
    if not provider.active:
        raise Conflict(INACTIVE)
    if not provider.email:
        raise Invalid(NO_EMAIL)
    if await live_provider_membership(db, provider.id) is not None:
        raise Conflict(ALREADY_SIGNS_IN)
    person = await _account_for(db, provider)
    membership = await invite_to(
        db,
        person,
        provider.practice_id,
        PROVIDER_ROLE,
        invited_by=actor.user.id,
        invited_name=provider.name,
        provider_id=provider.id,
    )
    await tell_newcomer(db, messenger, Member(person, membership), actor.own_practice.name)
    _record(db, actor, SIGN_IN_INVITED, provider)
    await db.commit()
    return person


async def resend_provider_invite(db: AsyncSession, messenger: Messenger, actor: Actor, provider_id: str) -> None:
    await _count_email(db, actor, provider_id)
    provider = await _provider(db, actor, provider_id)
    membership = await live_provider_membership(db, provider.id)
    if membership is None:
        raise NotFound(NO_SIGN_IN)
    person = await db.get_one(User, membership.user_id)
    if membership.status != INVITED:
        raise Conflict(NOT_PENDING)
    await tell_newcomer(db, messenger, Member(person, membership), actor.own_practice.name)
    _record(db, actor, SIGN_IN_RESENT, provider)
    await db.commit()


async def reset_provider_two_step(db: AsyncSession, actor: Actor, provider_id: str) -> None:
    provider = await _provider(db, actor, provider_id)
    membership = await live_provider_membership(db, provider.id)
    if membership is None:
        raise NotFound(NO_SIGN_IN)
    if membership.status == INVITED:
        raise Conflict(NOT_JOINED)
    record_access(db, actor, TWO_STEP_RESET, detail=provider.name)
    await reset_two_step(db, actor, await db.get_one(User, membership.user_id))


async def remove_provider_sign_in(db: AsyncSession, actor: Actor, provider_id: str) -> None:
    provider = await _provider(db, actor, provider_id)
    if not await end_provider_sign_in(db, actor, provider):
        raise NotFound(NO_SIGN_IN)
    await db.commit()


async def end_provider_sign_in(db: AsyncSession, actor: Actor, provider: Provider) -> bool:
    membership = await live_provider_membership(db, provider.id)
    if membership is None:
        return False
    person = await db.get_one(User, membership.user_id)
    membership.ended_at = utcnow()
    retire_legacy_link(person)
    await end_practice_sessions(db, person, provider.practice_id, reason=SIGN_IN_ENDED, client=actor.client)
    _record(db, actor, SIGN_IN_ENDED, provider)
    return True


async def _count_email(db: AsyncSession, actor: Actor, provider_id: str) -> None:
    email = await db.scalar(
        select(Provider.email).where(Provider.id == provider_id, Provider.practice_id == actor.practice_id)
    )
    if email:
        await hit_team_email(db, actor.practice_id, email)


async def _provider(db: AsyncSession, actor: Actor, provider_id: str) -> Provider:
    provider = await db.get(Provider, provider_id, with_for_update=True)
    if provider is None or provider.practice_id != actor.practice_id or provider.removed_at is not None:
        raise NotFound(NOT_FOUND)
    return provider


async def _account_for(db: AsyncSession, provider: Provider) -> User:
    address = await hold_email(db, provider.email or "")
    person = await account_by_email(db, address, (PRACTICE_REALM,))
    if person is None:
        if await email_in_use(db, address, PRACTICE_REALM):
            raise Conflict(EMAIL_TAKEN)
        person = User(email=address, name=provider.name, role=PROVIDER_ROLE, status=INVITED)
        db.add(person)
        await db.flush()
        return person
    current = await membership_in(db, person.id, provider.practice_id)
    if current is not None and current.ended_at is None:
        raise Conflict(TEAM_EMAIL)
    return person


def _record(db: AsyncSession, actor: Actor, action: str, provider: Provider) -> None:
    record_access(db, actor, action, detail=provider.name)
    record_activity(db, actor, action, practice_id=provider.practice_id, detail=provider.name)
