from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from weakref import WeakSet
from zoneinfo import ZoneInfo

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import today_in, zone_named
from app.core.db import get_session
from app.core.errors import Forbidden, Unauthorized
from app.core.link_sessions import link_retired
from app.core.realms import request_site
from app.core.roles import ALWAYS_TWO_STEP, HQ, HQ_ROLE, INVITEE_ROLE, ORGANIZATION_ROLE, PLAN_MANAGERS, PROVIDERS
from app.core.security import TokenError, read_token
from app.models import (
    HQ_REALM,
    Organization,
    OrganizationMembership,
    Practice,
    PracticeMembership,
    Provider,
    Session,
    User,
    utcnow,
)
from app.models.organizations import ACTIVE_ORGANIZATION
from app.models.review_audit import VIA_ACCOUNT, VIA_LINK

ACTIVE_PRACTICE_STATUSES = ("trial", "active")
ACTIVE_MEMBERSHIP = "active"
INVITED_MEMBERSHIP = "invited"
ACTIVITY_WRITE_INTERVAL = timedelta(minutes=1)
NO_ROLE = ""
SESSION_ENDED = "session ended"
LINK_SESSION_ENDED = "verification expired"
ROLE_REFUSED = "your role cannot do this"
PRACTICE_CLAIM = "prc"
ORGANIZATION_ADMIN = "admin"
ROLE_CLAIM = "rol"
SIGNED_IN_CLAIM = "sin"
SESSION_CLAIM = "sid"
PROVIDER_SESSION_LIMIT = timedelta(hours=12)
SIGN_IN_AGAIN_TO_SIGN = "sign in again before signing: your sign-in is more than 12 hours old"

Db = Annotated[AsyncSession, Depends(get_session)]
ROLE_GUARDS: WeakSet[Callable[..., Awaitable[Actor]]] = WeakSet()


@dataclass(frozen=True)
class Actor:
    user: User
    practice: Practice | None
    ip: str | None
    user_agent: str | None
    billing_only_since: date | None = None
    membership: PracticeMembership | None = None
    signed_in_at: datetime | None = None
    two_step: bool = False
    standing_role: str = ORGANIZATION_ROLE

    @property
    def role(self) -> str:
        return role_of(self.user, self.membership)

    @property
    def own_practice(self) -> Practice:
        if self.practice is None:
            raise Forbidden("this action needs a practice account")
        return self.practice

    @property
    def practice_id(self) -> str:
        return self.own_practice.id

    @property
    def zone(self) -> ZoneInfo:
        return zone_named(self.own_practice.time_zone)

    @property
    def client(self) -> Client:
        return Client(self.ip, self.user_agent)

    @property
    def access(self) -> PracticeAccess:
        if self.membership is None and self.user.realm != HQ_REALM:
            return PracticeAccess(None, None, self.standing_role)
        return PracticeAccess(self.practice, self.membership)


@dataclass(frozen=True)
class Client:
    ip: str | None
    agent: str | None


@dataclass(frozen=True)
class ProviderActor:
    provider_id: str
    practice_id: str
    link_id: str | None
    ip: str | None
    user_agent: str | None
    verified_at: datetime
    via: str = VIA_LINK
    user_id: str | None = None
    user_email: str | None = None

    @property
    def signed_in(self) -> bool:
        return self.via == VIA_ACCOUNT


class SignInAgain(Forbidden):
    code = "sign_in_again"


class PlanEnded(Forbidden):
    code = "plan_ended"

    def __init__(self, ended_on: date) -> None:
        super().__init__(f"This practice's plan ended on {ended_on.isoformat()}")


def plan_ended_on(practice: Practice | None) -> date | None:
    if practice is None or practice.renews_on is None:
        return None
    return practice.renews_on if practice.renews_on < today_in(zone_named(practice.time_zone)) else None


@dataclass(frozen=True)
class PracticeAccess:
    practice: Practice | None
    membership: PracticeMembership | None
    standing_role: str = HQ_ROLE

    @property
    def role(self) -> str:
        return self.membership.role if self.membership is not None else self.standing_role

    @property
    def practice_id(self) -> str | None:
        return self.practice.id if self.practice is not None else None


HQ_ACCESS = PracticeAccess(None, None)
ORGANIZATION_ACCESS = PracticeAccess(None, None, ORGANIZATION_ROLE)
INVITEE_ACCESS = PracticeAccess(None, None, INVITEE_ROLE)


def role_of(user: User, membership: PracticeMembership | None) -> str:
    if membership is not None:
        return membership.role
    return HQ_ROLE if user.realm == HQ_REALM else NO_ROLE


async def ensure_practice_open(db: AsyncSession, user: User, role: str, practice: Practice | None) -> None:
    if role in HQ:
        return
    if practice is None or practice.status not in ACTIVE_PRACTICE_STATUSES:
        raise Unauthorized("your practice is not active")
    ended_on = plan_ended_on(practice)
    if ended_on is not None and role not in (*PLAN_MANAGERS, *PROVIDERS) and not await pays_for(db, user, practice):
        raise PlanEnded(ended_on)


async def pays_for(db: AsyncSession, user: User, practice: Practice) -> bool:
    if practice.organization_id is None:
        return False
    found = await db.scalar(
        select(OrganizationMembership.id).where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.organization_id == practice.organization_id,
            OrganizationMembership.role == ORGANIZATION_ADMIN,
            OrganizationMembership.ended_at.is_(None),
        )
    )
    return found is not None


def billing_only_since(role: str, practice: Practice | None) -> date | None:
    return None if role in (*HQ, *PROVIDERS) else plan_ended_on(practice)


def needs_two_step(access: PracticeAccess) -> bool:
    if access.role in ALWAYS_TWO_STEP:
        return True
    return access.practice is not None and access.role in access.practice.mfa_roles


async def active_membership(db: AsyncSession, user_id: str, practice_id: str) -> PracticeMembership | None:
    return await db.scalar(
        select(PracticeMembership).where(
            PracticeMembership.user_id == user_id,
            PracticeMembership.practice_id == practice_id,
            PracticeMembership.status == ACTIVE_MEMBERSHIP,
            PracticeMembership.ended_at.is_(None),
        )
    )


async def administers_organization(db: AsyncSession, user: User) -> bool:
    found = await db.scalar(
        select(OrganizationMembership.id)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.role == ORGANIZATION_ADMIN,
            OrganizationMembership.ended_at.is_(None),
            Organization.status == ACTIVE_ORGANIZATION,
        )
        .limit(1)
    )
    return found is not None


async def has_invitation(db: AsyncSession, user: User) -> bool:
    found = await db.scalar(
        select(PracticeMembership.id)
        .join(Practice, Practice.id == PracticeMembership.practice_id)
        .where(
            PracticeMembership.user_id == user.id,
            PracticeMembership.status == INVITED_MEMBERSHIP,
            PracticeMembership.ended_at.is_(None),
            Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
        )
        .limit(1)
    )
    return found is not None


async def practice_access(db: AsyncSession, user: User, practice_id: str | None) -> PracticeAccess:
    if user.realm == HQ_REALM:
        return HQ_ACCESS
    if practice_id is None and await administers_organization(db, user):
        return ORGANIZATION_ACCESS
    if practice_id is None:
        return INVITEE_ACCESS
    membership = await active_membership(db, user.id, practice_id)
    if membership is None:
        raise Unauthorized(SESSION_ENDED)
    practice = await db.get_one(Practice, membership.practice_id)
    await ensure_practice_open(db, user, membership.role, practice)
    return PracticeAccess(practice, membership)


def bearer(authorization: str | None) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("sign in required")
    return token


async def session_actor(request: Request, db: Db, authorization: Annotated[str | None, Header()] = None) -> Actor:
    try:
        claims = read_token(bearer(authorization), "access")
    except TokenError as error:
        raise Unauthorized("session expired") from error
    user = await db.get(User, claims["sub"])
    if user is None or user.status != "active" or user.token_version != claims.get("ver"):
        raise Unauthorized(SESSION_ENDED)
    if user.realm not in request_site(request).realms:
        raise Unauthorized(SESSION_ENDED)
    session = await _live_session(db, user, claims)
    access = await practice_access(db, user, claims.get(PRACTICE_CLAIM))
    if access.role != claims.get(ROLE_CLAIM):
        raise Unauthorized(SESSION_ENDED)
    now = utcnow()
    if user.last_active_at is None or now - user.last_active_at > ACTIVITY_WRITE_INTERVAL:
        user.last_active_at = now
        await db.commit()
    ip = request.client.host if request.client else None
    since = billing_only_since(access.role, access.practice)
    agent = request.headers.get("user-agent")
    two_step = user.mfa_enabled or session.idp_two_step
    signed_in_at = _signed_in_at(claims)
    return Actor(
        user, access.practice, ip, agent, since, access.membership, signed_in_at, two_step, access.standing_role
    )


async def _live_session(db: AsyncSession, user: User, claims: dict[str, object]) -> Session:
    session_id = claims.get(SESSION_CLAIM)
    session = await db.get(Session, session_id) if isinstance(session_id, str) else None
    if (
        session is None
        or session.user_id != user.id
        or session.revoked_at is not None
        or session.expires_at < utcnow()
        or session.practice_id != claims.get(PRACTICE_CLAIM)
    ):
        raise Unauthorized(SESSION_ENDED)
    return session


def _signed_in_at(claims: dict[str, object]) -> datetime | None:
    moment = claims.get(SIGNED_IN_CLAIM)
    return datetime.fromtimestamp(moment, UTC) if isinstance(moment, int) else None


async def current_actor(actor: Annotated[Actor, Depends(session_actor)]) -> Actor:
    if actor.billing_only_since is not None:
        raise PlanEnded(actor.billing_only_since)
    return actor


def require(*roles: str) -> Callable[..., Awaitable[Actor]]:
    async def guard(actor: Annotated[Actor, Depends(current_actor)]) -> Actor:
        return _in_role(actor, roles)

    ROLE_GUARDS.add(guard)
    return guard


def require_for_billing(*roles: str) -> Callable[..., Awaitable[Actor]]:
    async def guard(actor: Annotated[Actor, Depends(session_actor)]) -> Actor:
        return _in_role(actor, roles)

    ROLE_GUARDS.add(guard)
    return guard


def _in_role(actor: Actor, roles: tuple[str, ...]) -> Actor:
    if actor.role not in roles:
        raise Forbidden(ROLE_REFUSED)
    return actor


provider_member = require(*PROVIDERS)


async def provider_account(db: Db, actor: Annotated[Actor, Depends(provider_member)]) -> ProviderActor:
    membership = actor.membership
    provider = await db.get(Provider, membership.provider_id) if membership and membership.provider_id else None
    if provider is None or provider.practice_id != actor.practice_id or not provider.active or provider.removed_at:
        raise Forbidden(ROLE_REFUSED)
    if actor.signed_in_at is None:
        raise Unauthorized(SESSION_ENDED)
    agent = actor.user_agent
    return ProviderActor(
        provider_id=provider.id,
        practice_id=provider.practice_id,
        link_id=None,
        ip=actor.ip,
        user_agent=agent,
        verified_at=actor.signed_in_at,
        via=VIA_ACCOUNT,
        user_id=actor.user.id,
        user_email=actor.user.email,
    )


async def signing_provider_account(actor: Annotated[ProviderActor, Depends(provider_account)]) -> ProviderActor:
    if utcnow() - actor.verified_at > PROVIDER_SESSION_LIMIT:
        raise SignInAgain(SIGN_IN_AGAIN_TO_SIGN)
    return actor


async def provider_works_at(db: AsyncSession, provider_id: str, practice_id: str) -> bool:
    provider = await db.get(Provider, provider_id)
    practice = await db.get(Practice, practice_id)
    return (
        provider is not None
        and practice is not None
        and provider.practice_id == practice.id
        and provider.active
        and provider.removed_at is None
        and practice.status in ACTIVE_PRACTICE_STATUSES
    )


async def current_provider(
    request: Request, db: Db, authorization: Annotated[str | None, Header()] = None
) -> ProviderActor:
    try:
        claims = read_token(bearer(authorization), "provider")
    except TokenError as error:
        raise Unauthorized(LINK_SESSION_ENDED) from error
    if not all(isinstance(claims.get(name), str) for name in ("sub", "prc", "lnk")) or not isinstance(
        claims.get("ath"), int
    ):
        raise Unauthorized(LINK_SESSION_ENDED)
    if await link_retired(db, claims["lnk"]) or not await provider_works_at(db, claims["sub"], claims["prc"]):
        raise Unauthorized(LINK_SESSION_ENDED)
    return ProviderActor(
        claims["sub"],
        claims["prc"],
        claims["lnk"],
        request.client.host if request.client else None,
        request.headers.get("user-agent"),
        datetime.fromtimestamp(claims["ath"], UTC),
    )
