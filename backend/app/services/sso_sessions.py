from __future__ import annotations

from collections.abc import Collection, Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import DomainClaim, Session, User
from app.services.domain_claims import ClaimScope
from app.services.email_domains import domain_of
from app.services.memberships import active_members
from app.services.sign_in_reach import Reach, reach_of
from app.services.sso_policy import owner_practice_ids
from app.services.user_sessions import (
    SignedInDevice,
    end_device_session,
    end_other_sessions,
    end_own_sign_ins,
    end_practice_sessions,
    signed_in_devices,
)

__all__ = [
    "REQUIRED_NOW",
    "devices_in_reach",
    "end_covered_sessions",
    "end_device_in_reach",
    "end_dropped_break_glass",
    "end_others_in_reach",
    "end_outside_sign_ins",
]

REQUIRED_NOW = "single sign-on required"


async def end_covered_sessions(
    db: AsyncSession, actor: Actor, scope: ClaimScope, claim_ids: Collection[str], *, kept: Collection[str]
) -> None:
    if not claim_ids:
        return
    domains = set(await db.scalars(select(DomainClaim.domain).where(DomainClaim.id.in_(claim_ids))))
    practice_ids = await owner_practice_ids(db, practice_id=scope.practice_id, organization_id=scope.organization_id)
    for practice_id in practice_ids:
        for person in (await db.scalars(active_members(practice_id, User))).all():
            if domain_of(person.email) in domains and person.id not in {actor.user.id, *kept}:
                await end_practice_sessions(db, person, practice_id, reason=REQUIRED_NOW, client=actor.client)


async def end_dropped_break_glass(
    db: AsyncSession, actor: Actor, scope: ClaimScope, person_ids: Collection[str]
) -> None:
    if not person_ids:
        return
    people = (await db.scalars(select(User).where(User.id.in_(person_ids)))).all()
    practice_ids = await owner_practice_ids(db, practice_id=scope.practice_id, organization_id=scope.organization_id)
    for practice_id in practice_ids:
        await end_outside_sign_ins(db, actor, people, practice_id)


async def end_outside_sign_ins(db: AsyncSession, actor: Actor, people: Iterable[User], practice_id: str) -> None:
    for person in people:
        if person.id == actor.user.id:
            continue
        if not (await reach_of(db, person, None)).opens(practice_id):
            await end_own_sign_ins(db, person, practice_id, reason=REQUIRED_NOW, client=actor.client)


def _reached(session: Session, reach: Reach) -> bool:
    return session.sso_connection_id == reach.connection_id or session.practice_id in reach.practices


async def devices_in_reach(db: AsyncSession, actor: Actor, refresh: str | None) -> list[SignedInDevice]:
    devices = await signed_in_devices(db, actor.user, refresh)
    if actor.sso_connection_id is None:
        return devices
    reach = await reach_of(db, actor.user, actor.sso_connection_id)
    return [device for device in devices if _reached(device.session, reach)]


async def end_device_in_reach(db: AsyncSession, actor: Actor, session_id: str) -> None:
    session = await db.get(Session, session_id)
    if actor.sso_connection_id is not None and session is not None and session.user_id == actor.user.id:
        reach = await reach_of(db, actor.user, actor.sso_connection_id)
        if not _reached(session, reach):
            raise reach.refusal()
    await end_device_session(db, actor.user, session_id, client=actor.client)


async def end_others_in_reach(db: AsyncSession, actor: Actor, refresh: str | None) -> None:
    if actor.sso_connection_id is None:
        await end_other_sessions(db, actor.user, refresh, client=actor.client)
        return
    for device in await devices_in_reach(db, actor, refresh):
        if not device.current:
            await end_device_session(db, actor.user, device.session.id, client=actor.client)
