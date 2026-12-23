from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ACTIVE_MEMBERSHIP, PracticeAccess, administers_organization, needs_two_step
from app.core.security import mfa_secret_is_current, mfa_setup_secret, mfa_step_for, open_mfa_secret, seal_mfa_secret
from app.models import PRACTICE_REALM, Practice, PracticeMembership, User
from app.services.sso_policy import opened_by, route_for_email


def enrol_secret(user: User, setup_token: str) -> str:
    secret = mfa_setup_secret(setup_token)
    user.mfa_secret, user.mfa_last_step = seal_mfa_secret(secret), None
    return secret


def accept_code(user: User, code: str) -> bool:
    if user.mfa_secret is None:
        return False
    secret = open_mfa_secret(user.mfa_secret)
    step = mfa_step_for(secret, code.strip(), after=user.mfa_last_step)
    if step is None:
        return False
    user.mfa_last_step = step
    if not mfa_secret_is_current(user.mfa_secret):
        user.mfa_secret = seal_mfa_secret(secret)
    return True


def replace_secret(user: User, setup_token: str, code: str) -> bool:
    secret = mfa_setup_secret(setup_token)
    step = mfa_step_for(secret, code.strip(), after=None)
    if step is None:
        return False
    user.mfa_secret, user.mfa_last_step = seal_mfa_secret(secret), step
    return True


def forget_two_step(user: User) -> None:
    user.mfa_enabled, user.mfa_secret, user.mfa_last_step = False, None, None


async def two_step_required(db: AsyncSession, user: User, standing: PracticeAccess) -> bool:
    return needs_two_step(standing) or await administers_organization(db, user)


async def single_sign_on_needs_two_step(db: AsyncSession, user: User) -> bool:
    route = await route_for_email(db, user.email) if user.realm == PRACTICE_REALM else None
    if route is None or not route.covers(user):
        return False
    places = await db.execute(
        select(Practice, PracticeMembership)
        .join(PracticeMembership, PracticeMembership.practice_id == Practice.id)
        .where(
            PracticeMembership.user_id == user.id,
            PracticeMembership.status == ACTIVE_MEMBERSHIP,
            PracticeMembership.ended_at.is_(None),
            Practice.id.in_(await opened_by(db, route.connection)),
        )
    )
    return any(needs_two_step(PracticeAccess(practice, membership)) for practice, membership in places)
