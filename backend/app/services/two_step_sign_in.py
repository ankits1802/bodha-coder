from __future__ import annotations

import base64
import logging
import secrets
from dataclasses import dataclass, replace

import qrcode
import qrcode.image.svg
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.deps import PRACTICE_CLAIM, Client, PracticeAccess
from app.core.errors import AppError, Invalid, OwnSignInRequired, Unauthorized
from app.core.security import TokenError, issue_token, mfa_setup_secret, mfa_uri, read_token
from app.models import SsoConnection, User
from app.services.auth import (
    CONNECTION_CLAIM,
    MFA_SETUP_MINUTES,
    PASSWORD_METHOD,
    SIGN_IN_AGAIN,
    VERSION_CLAIM,
    MfaChallenge,
    Tokens,
    refuse_sign_in,
    standing_for,
    start_session,
)
from app.services.auth_events import AuthEventFacts, record_auth_event
from app.services.rate_limits import MFA_PER_USER, hit
from app.services.recovery_codes import replace_recovery_codes, use_recovery_code
from app.services.sso_policy import works_elsewhere
from app.services.two_step import accept_code, enrol_secret, replace_secret
from app.services.user_sessions import end_all_sessions

__all__ = [
    "MfaEnrolment",
    "mfa_enrol",
    "mfa_recover",
    "mfa_verify",
    "start_new_phone",
]

TWO_STEP_CODE = "two-step code"
RECOVERY_CODE = "recovery code"
NEW_PHONE = "on a new phone"
NEW_PHONE_CLAIM = "new_phone"
SET_UP_YOURSELF = (
    "you also work outside this single sign-on; sign in with your password or Google, Microsoft or Yahoo to set up "
    "two-step verification, then use single sign-on again"
)
WRONG_CODE = "that code is not correct"
WRONG_RECOVERY_CODE = "that recovery code is not correct"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MfaEnrolment:
    secret: str
    uri: str
    qr_image: str


@dataclass(frozen=True)
class PendingSignIn:
    user: User
    method: str
    standing: PracticeAccess
    new_phone: bool
    connection_id: str | None


async def _pending(db: AsyncSession, mfa_token: str, realms: tuple[str, ...]) -> PendingSignIn:
    try:
        claims = read_token(mfa_token, "mfa")
    except TokenError as error:
        raise Unauthorized(SIGN_IN_AGAIN) from error
    user = await db.get(User, claims["sub"])
    if user is None or user.status != "active" or user.realm not in realms:
        raise Unauthorized(SIGN_IN_AGAIN)
    if claims.get(VERSION_CLAIM) != user.token_version:
        raise Unauthorized(SIGN_IN_AGAIN)
    connection_id = claims.get(CONNECTION_CLAIM)
    standing = await standing_for(db, user, claims.get(PRACTICE_CLAIM), connection_id=connection_id)
    new_phone = claims.get(NEW_PHONE_CLAIM) is True
    return PendingSignIn(user, str(claims.get("via", PASSWORD_METHOD)), standing, new_phone, connection_id)


async def _session_for(db: AsyncSession, pending: PendingSignIn, client: Client) -> Tokens:
    return await start_session(
        db,
        pending.user,
        pending.standing,
        method=pending.method,
        client=client,
        connection_id=pending.connection_id,
        two_step_passed=True,
    )


async def _ensure_sets_up_own(db: AsyncSession, pending: PendingSignIn) -> None:
    if pending.connection_id is None:
        return
    connection = await db.get(SsoConnection, pending.connection_id)
    if connection is None or await works_elsewhere(db, pending.user, connection):
        raise OwnSignInRequired(SET_UP_YOURSELF)


async def mfa_enrol(db: AsyncSession, mfa_token: str, realms: tuple[str, ...]) -> MfaEnrolment:
    pending = await _pending(db, mfa_token, realms)
    user = pending.user
    if user.mfa_enabled and not pending.new_phone:
        raise Invalid("two-step verification is already set up")
    if not user.mfa_enabled:
        await _ensure_sets_up_own(db, pending)
    secret = mfa_setup_secret(mfa_token) if pending.new_phone else enrol_secret(user, mfa_token)
    await db.commit()
    uri = mfa_uri(secret, user.email)
    svg = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage).to_string()
    return MfaEnrolment(secret, uri, "data:image/svg+xml;base64," + base64.b64encode(svg).decode())


async def mfa_verify(
    db: AsyncSession, messenger: Messenger, mfa_token: str, code: str, *, realms: tuple[str, ...], client: Client
) -> Tokens:
    pending = await _pending(db, mfa_token, realms)
    user = pending.user
    if not user.mfa_enabled:
        await _ensure_sets_up_own(db, pending)
    await hit(db, MFA_PER_USER, user.id)
    accepted = replace_secret(user, mfa_token, code) if pending.new_phone else accept_code(user, code)
    if not accepted:
        await refuse_sign_in(db, user, AuthEventFacts(client, detail=TWO_STEP_CODE), WRONG_CODE)
    if user.mfa_enabled and not pending.new_phone:
        return await _session_for(db, pending, client)
    tokens = await _set_up(db, pending, client)
    await _tell_two_step_on(messenger, user, new_phone=pending.new_phone)
    return tokens


async def _set_up(db: AsyncSession, pending: PendingSignIn, client: Client) -> Tokens:
    user, detail = pending.user, NEW_PHONE if pending.new_phone else None
    user.mfa_enabled = True
    await record_auth_event(db, "two_step_on", user, AuthEventFacts(client, detail=detail))
    reason = " ".join(part for part in ("two-step set up", detail) if part)
    await end_all_sessions(db, user, reason=reason, client=client)
    codes = await replace_recovery_codes(db, user)
    tokens = await _session_for(db, pending, client)
    return replace(tokens, recovery_codes=codes)


async def _tell_two_step_on(messenger: Messenger, user: User, *, new_phone: bool) -> None:
    done = "set up on a new phone" if new_phone else "turned on"
    try:
        await messenger.email(
            user.email,
            subject=f"Two-step verification was {done}",
            body=(
                f"{user.name}, two-step verification was {done} for your Bodha Assure account, and your other devices "
                "were signed out. If this was not you, change your password with Forgot password on the sign-in page "
                "and tell your admin."
            ),
        )
    except AppError as error:
        logger.warning("notice of two-step verification was not sent: %s", error.message)


async def mfa_recover(
    db: AsyncSession, mfa_token: str, recovery_code: str, *, realms: tuple[str, ...], client: Client
) -> Tokens:
    pending = await _recovered(db, mfa_token, recovery_code, realms=realms, client=client)
    return await _session_for(db, pending, client)


async def start_new_phone(
    db: AsyncSession, mfa_token: str, recovery_code: str, *, realms: tuple[str, ...], client: Client
) -> MfaChallenge:
    pending = await _recovered(db, mfa_token, recovery_code, realms=realms, client=client)
    await db.commit()
    claims = {
        "via": pending.method,
        PRACTICE_CLAIM: pending.standing.practice_id,
        "attempt": secrets.token_urlsafe(9),
        VERSION_CLAIM: pending.user.token_version,
        NEW_PHONE_CLAIM: True,
        CONNECTION_CLAIM: pending.connection_id,
    }
    return MfaChallenge("setup", issue_token("mfa", pending.user.id, MFA_SETUP_MINUTES, **claims))


async def _recovered(
    db: AsyncSession, mfa_token: str, recovery_code: str, *, realms: tuple[str, ...], client: Client
) -> PendingSignIn:
    pending = await _pending(db, mfa_token, realms)
    user = pending.user
    await hit(db, MFA_PER_USER, user.id)
    if not user.mfa_enabled or not await use_recovery_code(db, user, recovery_code):
        await refuse_sign_in(db, user, AuthEventFacts(client, detail=RECOVERY_CODE), WRONG_RECOVERY_CODE)
    await record_auth_event(db, "recovery_code_used", user, AuthEventFacts(client))
    return replace(pending, method=f"{pending.method} and a recovery code")
