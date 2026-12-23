from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import (
    ACTIVE_PRACTICE_STATUSES,
    Client,
    PracticeAccess,
    active_membership,
    ensure_practice_open,
    passed_two_step,
)
from app.core.errors import Forbidden, Unauthorized
from app.models import HQ_REALM, Practice, User, utcnow
from app.services.auth import SIGN_IN_AGAIN, MfaChallenge, Tokens, access_token_for, two_step_challenge
from app.services.auth_events import AuthEventFacts, record_auth_event
from app.services.refresh_tokens import rotate, usable_session
from app.services.sign_in_reach import reach_of
from app.services.two_step import two_step_required

__all__ = ["NOT_A_MEMBER", "PRACTICE_CLOSED", "ensure_in_reach", "switch_practice"]

NOT_A_MEMBER = "you are not an active member of that practice"
PRACTICE_CLOSED = "that practice is not active"
SWITCH_METHOD = "a practice switch"


async def switch_practice(
    db: AsyncSession, user: User, refresh: str | None, practice_id: str, *, client: Client
) -> Tokens | MfaChallenge:
    now = utcnow()
    await db.refresh(user, with_for_update=True)
    session = await usable_session(db, refresh, now) if refresh else None
    if session is None or refresh is None or session.user_id != user.id:
        raise Unauthorized(SIGN_IN_AGAIN)
    standing = await _standing_in(db, user, practice_id)
    await ensure_in_reach(db, user, session.sso_connection_id, practice_id)
    if not passed_two_step(user, session) and (user.mfa_enabled or await two_step_required(db, user, standing)):
        return two_step_challenge(user, SWITCH_METHOD, standing, connection_id=session.sso_connection_id)
    rotated = rotate(session, refresh, now)
    session.practice_id = practice_id
    user.last_practice_id = practice_id
    await record_auth_event(db, "practice_switched", user, AuthEventFacts(client, practice_id=practice_id))
    await db.commit()
    access = access_token_for(user, standing, signed_in_at=session.created_at, session_id=session.id)
    return Tokens(access, rotated, user, standing)


async def ensure_in_reach(db: AsyncSession, user: User, connection_id: str | None, practice_id: str) -> None:
    (await reach_of(db, user, connection_id)).ensure_opens(practice_id)


async def _standing_in(db: AsyncSession, user: User, practice_id: str) -> PracticeAccess:
    membership = None if user.realm == HQ_REALM else await active_membership(db, user.id, practice_id)
    if membership is None:
        raise Forbidden(NOT_A_MEMBER)
    practice = await db.get_one(Practice, practice_id)
    if practice.status not in ACTIVE_PRACTICE_STATUSES:
        raise Forbidden(PRACTICE_CLOSED)
    await ensure_practice_open(db, user, membership.role, practice)
    return PracticeAccess(practice, membership)
