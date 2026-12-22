from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.deps import Actor, Client
from app.core.errors import Conflict
from app.core.roles import ADMINS, ROLE_TITLES
from app.models import (
    ACCESS_DETAIL_LENGTH,
    Organization,
    OrganizationMembership,
    Practice,
    PracticeMembership,
    User,
    utcnow,
)
from app.services.audit_log import SystemActor, record_activity, record_system_access
from app.services.drive_connections import end_drive_connections
from app.services.memberships import ACTIVE, active_members, ensure_admin_remains, retire_legacy_link
from app.services.organization_practices import ORGANIZATION_SOURCE
from app.services.user_sessions import end_practice_sessions

__all__ = [
    "ACCESS_ENDED",
    "ACCESS_KEPT",
    "PRACTICE_LEFT",
    "EndedAccess",
    "end_self_given_access",
    "record_practice_left",
    "tell_practice_admins",
]

BODHA_HQ = SystemActor("bodha-hq", "Bodha HQ")
ACCESS_ENDED = "access of organization admin ended"
ACCESS_KEPT = "access of former organization admin kept"
PRACTICE_LEFT = "practice left organization"
ONLY_ADMIN = "the only admin of the practice"


def _self_given(organization_id: str) -> Select[tuple[PracticeMembership, Practice]]:
    added_the_practice = and_(
        PracticeMembership.invited_by.is_(None),
        Practice.signup["source"].astext == ORGANIZATION_SOURCE,
        Practice.signup["accepted_by"].astext == PracticeMembership.user_id,
    )
    return (
        select(PracticeMembership, Practice)
        .join(Practice, Practice.id == PracticeMembership.practice_id)
        .where(
            Practice.organization_id == organization_id,
            PracticeMembership.status == ACTIVE,
            PracticeMembership.ended_at.is_(None),
            or_(PracticeMembership.invited_by == PracticeMembership.user_id, added_the_practice),
        )
        .order_by(Practice.id)
    )


@dataclass(frozen=True)
class EndedAccess:
    practices: list[Practice] = field(default_factory=list)
    drive_grants: list[str] = field(default_factory=list, repr=False)


async def end_self_given_access(
    db: AsyncSession, actor: Actor, organization: Organization, person: User
) -> EndedAccess:
    held = _self_given(organization.id).where(PracticeMembership.user_id == person.id)
    ended = EndedAccess()
    for membership, practice in (await db.execute(held)).tuples().all():
        detail = f"{person.name} as {ROLE_TITLES.get(membership.role, membership.role)}, {organization.name}"
        if not await _others_remain(db, membership):
            _record(db, actor, practice, ACCESS_KEPT, f"{detail}: {ONLY_ADMIN}")
            continue
        membership.ended_at = utcnow()
        retire_legacy_link(person)
        await end_practice_sessions(db, person, practice.id, reason=ACCESS_ENDED, client=Client(None, None))
        ended.drive_grants.extend(await end_drive_connections(db, practice.id, user_id=person.id))
        _record(db, actor, practice, ACCESS_ENDED, detail)
        ended.practices.append(practice)
    return ended


async def tell_practice_admins(
    db: AsyncSession, messenger: Messenger, practices: list[Practice], person: User, organization: Organization
) -> None:
    for practice in practices:
        emails = await db.scalars(active_members(practice.id, User.email, roles=ADMINS).order_by(User.email))
        for email in emails.all():
            await messenger.email(
                email,
                subject=f"Organization access to {practice.name} ended",
                body=(
                    f"{person.name} is no longer an admin of {organization.name}, and the access they gave themselves "
                    f"to {practice.name} on Bodha Assure has ended."
                ),
            )


async def record_practice_left(db: AsyncSession, organization: Organization, practice: Practice) -> None:
    keeping = await db.execute(
        _self_given(organization.id)
        .join(OrganizationMembership, OrganizationMembership.user_id == PracticeMembership.user_id)
        .join(User, User.id == PracticeMembership.user_id)
        .where(
            Practice.id == practice.id,
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.ended_at.is_(None),
        )
        .with_only_columns(User.name, PracticeMembership.role)
        .order_by(None)
        .order_by(User.name)
    )
    names = ", ".join(f"{name} as {ROLE_TITLES.get(role, role)}" for name, role in keeping.tuples())
    detail = f"{organization.name}; organization admins who keep access: {names}" if names else organization.name
    record_system_access(db, BODHA_HQ, practice.id, PRACTICE_LEFT, detail=detail[:ACCESS_DETAIL_LENGTH])


async def _others_remain(db: AsyncSession, membership: PracticeMembership) -> bool:
    try:
        await ensure_admin_remains(db, membership)
    except Conflict:
        return False
    return True


def _record(db: AsyncSession, actor: Actor, practice: Practice, action: str, detail: str) -> None:
    record_system_access(db, BODHA_HQ, practice.id, action, detail=detail[:ACCESS_DETAIL_LENGTH])
    record_activity(db, actor, action, practice_id=practice.id, detail=detail)
