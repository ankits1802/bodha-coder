from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NoReturn

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import (
    PRACTICE_CLAIM,
    ROLE_CLAIM,
    SESSION_CLAIM,
    SIGNED_IN_CLAIM,
    Client,
    PracticeAccess,
    passed_two_step,
    practice_access,
)
from app.core.errors import AppError, Forbidden, Invalid, OwnSignInRequired, Unauthorized
from app.core.security import (
    digest,
    hash_password,
    issue_token,
    password_problem,
    random_token,
    verify_password,
)
from app.models import PRACTICE_REALM, Session, User, UserToken, new_id, utcnow
from app.services.account_lookup import account_by_email, normal_email
from app.services.audit_log import AGENT_LENGTH
from app.services.auth_events import SIGN_IN_FAILED, SIGNED_IN, AuthEventFacts, record_auth_event
from app.services.memberships import accept_linked_invitation, landing_access, name_on_first_use
from app.services.rate_limits import LOGIN_PER_EMAIL, LOGIN_PER_IP, forgive, hit
from app.services.refresh_tokens import known_session, past_practice_limit, rotate, usable_session
from app.services.sign_in_reach import reach_of
from app.services.sso_policy import SsoRequired, SsoRoute, ensure_password_allowed
from app.services.two_step import single_sign_on_needs_two_step, two_step_required
from app.services.user_sessions import end_all_sessions

MFA_TOKEN_MINUTES = 5
MFA_SETUP_MINUTES = 15
VERSION_CLAIM = "ver"
CONNECTION_CLAIM = "sso"
INVITE_PURPOSE = "invite"
TOKEN_HOURS = {INVITE_PURPOSE: 72, "reset": 1}
PASSWORD_EVENTS = {"invite": "password_set", "reset": "password_changed"}
SIGN_IN_REFUSED = "email or password is not correct"
SIGN_IN_AGAIN = "sign in again"
SIGNED_OUT_IDLE = "signed out after inactivity"
PASSWORD_METHOD = "password"
PASSWORD_CHANGED = "password changed"
BREAK_GLASS_METHOD = "a break-glass password"
SSO_REQUIRED_DETAIL = "password: single sign-on required"


class PasswordSaved(Forbidden):
    code = "password_saved"

    def __init__(self, reason: str) -> None:
        super().__init__(f"your password is saved; {reason[:1].lower()}{reason[1:]}")


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str
    user: User
    standing: PracticeAccess
    recovery_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class MfaChallenge:
    step: str
    token: str


async def login(
    db: AsyncSession, email: str, password: str, *, realms: tuple[str, ...], client: Client
) -> Tokens | MfaChallenge:
    address = normal_email(email)
    await hit(db, LOGIN_PER_EMAIL, address)
    await hit(db, LOGIN_PER_IP, client.ip)
    user = await account_by_email(db, address, realms)
    route = await _password_route(db, address, user, realms=realms, client=client)
    password_ok = verify_password(password, user.password_hash if user else None)
    if user is None or user.status != "active" or not password_ok:
        realm = realms[0] if len(realms) == 1 else None
        facts = AuthEventFacts(client, detail=PASSWORD_METHOD, email=address, realm=realm)
        refusal = SsoRequired() if route is not None and route.covers(user) else Unauthorized(SIGN_IN_REFUSED)
        await _refuse(db, user, facts, refusal)
    await forgive(db, LOGIN_PER_IP, client.ip)
    return await _password_sign_in(db, user, route, client)


async def _password_route(
    db: AsyncSession, address: str, user: User | None, *, realms: tuple[str, ...], client: Client
) -> SsoRoute | None:
    if PRACTICE_REALM not in realms:
        return None
    try:
        return await ensure_password_allowed(db, address, user)
    except SsoRequired:
        facts = AuthEventFacts(client, detail=SSO_REQUIRED_DETAIL, email=address, realm=PRACTICE_REALM)
        await record_auth_event(db, SIGN_IN_FAILED, user, facts)
        await db.commit()
        raise


async def _password_sign_in(
    db: AsyncSession, user: User, route: SsoRoute | None, client: Client
) -> Tokens | MfaChallenge:
    if route is not None and route.required and route.keeps_password(user):
        return two_step_challenge(user, BREAK_GLASS_METHOD, await standing_for(db, user, None))
    return await sign_in_user(db, user, method=PASSWORD_METHOD, client=client)


async def refuse_sign_in(db: AsyncSession, user: User | None, facts: AuthEventFacts, message: str) -> NoReturn:
    await _refuse(db, user, facts, Unauthorized(message))


async def _refuse(db: AsyncSession, user: User | None, facts: AuthEventFacts, refusal: AppError) -> NoReturn:
    await record_auth_event(db, SIGN_IN_FAILED, user, facts)
    await db.commit()
    raise refusal


async def sign_in_user(
    db: AsyncSession,
    user: User,
    *,
    method: str,
    client: Client,
    practice_id: str | None = None,
    connection_id: str | None = None,
) -> Tokens | MfaChallenge:
    standing = await standing_for(db, user, practice_id, connection_id=connection_id)
    if (
        user.mfa_enabled
        or await two_step_required(db, user, standing)
        or (connection_id is None and await single_sign_on_needs_two_step(db, user))
    ):
        return two_step_challenge(user, method, standing, connection_id=connection_id)
    return await start_session(db, user, standing, method=method, client=client, connection_id=connection_id)


def two_step_challenge(
    user: User, method: str, standing: PracticeAccess, *, connection_id: str | None = None
) -> MfaChallenge:
    step = "verify" if user.mfa_enabled else "setup"
    claims = {
        "via": method,
        PRACTICE_CLAIM: standing.practice_id,
        "attempt": secrets.token_urlsafe(9),
        VERSION_CLAIM: user.token_version,
        CONNECTION_CLAIM: connection_id,
    }
    minutes = MFA_TOKEN_MINUTES if user.mfa_enabled else MFA_SETUP_MINUTES
    return MfaChallenge(step, issue_token("mfa", user.id, minutes, **claims))


async def standing_for(
    db: AsyncSession, user: User, practice_id: str | None, *, connection_id: str | None = None
) -> PracticeAccess:
    reach = await reach_of(db, user, connection_id)
    if practice_id is None:
        return await landing_access(db, user, reach)
    reach.ensure_opens(practice_id)
    return await practice_access(db, user, practice_id)


async def start_session(
    db: AsyncSession,
    user: User,
    standing: PracticeAccess,
    *,
    method: str,
    client: Client,
    connection_id: str | None = None,
    idp_two_step: bool = False,
    two_step_passed: bool = False,
) -> Tokens:
    refresh = random_token()
    settings = get_settings()
    session_id = new_id()
    db.add(
        Session(
            id=session_id,
            user_id=user.id,
            practice_id=standing.practice_id,
            refresh_hash=digest(refresh),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
            ip=client.ip,
            user_agent=(client.agent or "")[:AGENT_LENGTH] or None,
            idp_two_step=idp_two_step,
            two_step_passed=two_step_passed,
            sso_connection_id=connection_id,
        )
    )
    user.last_active_at = utcnow()
    if standing.practice_id is not None:
        user.last_practice_id = standing.practice_id
    facts = AuthEventFacts(client, practice_id=standing.practice_id, detail=f"with {method}")
    await record_auth_event(db, SIGNED_IN, user, facts)
    await db.commit()
    access = access_token_for(user, standing, signed_in_at=utcnow(), session_id=session_id)
    return Tokens(access, refresh, user, standing)


def access_token_for(user: User, standing: PracticeAccess, *, signed_in_at: datetime, session_id: str) -> str:
    minutes = get_settings().access_token_minutes
    claims = {
        VERSION_CLAIM: user.token_version,
        PRACTICE_CLAIM: standing.practice_id,
        ROLE_CLAIM: standing.role,
        SIGNED_IN_CLAIM: int(signed_in_at.timestamp()),
        SESSION_CLAIM: session_id,
    }
    return issue_token("access", user.id, minutes, **claims)


async def refresh_session(db: AsyncSession, refresh: str, realms: tuple[str, ...]) -> Tokens:
    now = utcnow()
    session = await usable_session(db, refresh, now)
    if session is None:
        raise Unauthorized(SIGN_IN_AGAIN)
    if now - session.last_used_at > timedelta(minutes=get_settings().session_idle_minutes):
        session.revoked_at = now
        await db.commit()
        raise Unauthorized(SIGNED_OUT_IDLE)
    user = await db.get_one(User, session.user_id)
    if user.status != "active" or user.realm not in realms:
        raise Unauthorized(SIGN_IN_AGAIN)
    standing = await _renewed_standing(db, user, session)
    if past_practice_limit(standing.practice, session.last_used_at, now):
        session.revoked_at = now
        await db.commit()
        raise Unauthorized(SIGNED_OUT_IDLE)
    if not passed_two_step(user, session) and (user.mfa_enabled or await two_step_required(db, user, standing)):
        raise Unauthorized(SIGN_IN_AGAIN)
    rotated = rotate(session, refresh, now)
    session.practice_id = standing.practice_id
    await db.commit()
    access = access_token_for(user, standing, signed_in_at=session.created_at, session_id=session.id)
    return Tokens(access, rotated, user, standing)


async def _renewed_standing(db: AsyncSession, user: User, session: Session) -> PracticeAccess:
    if session.sso_connection_id is None and session.practice_id is not None:
        return await practice_access(db, user, session.practice_id)
    try:
        return await standing_for(db, user, session.practice_id, connection_id=session.sso_connection_id)
    except (OwnSignInRequired, SsoRequired) as error:
        raise Unauthorized(SIGN_IN_AGAIN) from error


async def logout(db: AsyncSession, refresh: str | None, *, client: Client) -> None:
    if not refresh:
        return
    session = await known_session(db, refresh)
    if session is None or session.revoked_at is not None:
        return
    session.revoked_at = utcnow()
    user = await db.get_one(User, session.user_id)
    await record_auth_event(db, "signed_out", user, AuthEventFacts(client, practice_id=session.practice_id))
    await db.commit()


async def issue_user_token(db: AsyncSession, user: User, purpose: str, *, practice_id: str | None = None) -> str:
    token = random_token()
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=digest(token),
            practice_id=practice_id,
            expires_at=utcnow() + timedelta(hours=TOKEN_HOURS[purpose]),
        )
    )
    return token


async def set_password(
    db: AsyncSession, token: str, password: str, realms: tuple[str, ...], client: Client
) -> Tokens | MfaChallenge:
    user = await _store_password(db, token, password, realms, client)
    try:
        route = await ensure_password_allowed(db, user.email, user) if user.realm == PRACTICE_REALM else None
        return await _password_sign_in(db, user, route, client)
    except (Unauthorized, Forbidden) as error:
        raise PasswordSaved(error.message) from error


async def _store_password(db: AsyncSession, token: str, password: str, realms: tuple[str, ...], client: Client) -> User:
    problem = password_problem(password)
    if problem is not None:
        raise Invalid(problem)
    row = await db.scalar(select(UserToken).where(UserToken.token_hash == digest(token)))
    if row is None or row.used_at is not None or row.expires_at < utcnow():
        raise Unauthorized("this link has expired")
    user = await db.get_one(User, row.user_id)
    if user.realm not in realms:
        raise Unauthorized("this link has expired")
    if user.status == "blocked":
        raise Unauthorized("this account is blocked")
    if user.realm == PRACTICE_REALM:
        await ensure_password_allowed(db, user.email, user)
    if row.purpose == INVITE_PURPOSE and row.practice_id is not None:
        await accept_linked_invitation(db, user, row.practice_id, client=client)
    else:
        await name_on_first_use(db, user, None)
    user.password_hash, user.status, row.used_at = hash_password(password), "active", utcnow()
    await record_auth_event(db, PASSWORD_EVENTS[row.purpose], user, AuthEventFacts(client))
    await end_all_sessions(db, user, reason=PASSWORD_CHANGED, client=client)
    await db.commit()
    return user
