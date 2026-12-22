from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.google_drive_auth import DriveAuthorizer
from app.core.deps import (
    ACTIVE_PRACTICE_STATUSES,
    HQ_ACCESS,
    INVITEE_ACCESS,
    ORGANIZATION_ACCESS,
    Client,
    PracticeAccess,
    ensure_practice_open,
)
from app.core.errors import Conflict, Forbidden, NotFound, Unauthorized
from app.core.roles import ADMINS, ROLE_TITLES
from app.models import HQ_REALM, Practice, PracticeMembership, User, utcnow
from app.models.accounts import PROVIDER_ROLE
from app.services.audit_log import SystemActor, record_practice_access, record_system_access
from app.services.drive_connections import end_drive_connections, revoke_grants
from app.services.sign_in_reach import EVERYWHERE, Reach, administered_in_reach, invited_in_reach
from app.services.user_sessions import end_practice_sessions

__all__ = [
    "ACTIVE",
    "BLOCKED",
    "INVITED",
    "LAST_ADMIN",
    "LIVE",
    "SEAT_HOLDING",
    "Invitation",
    "PracticeChoice",
    "accept_invitation",
    "accept_linked_invitation",
    "active_members",
    "decline_invitation",
    "enrol",
    "ensure_admin_remains",
    "invite_to",
    "landing_access",
    "leave_practice",
    "live_membership",
    "member_names",
    "membership_in",
    "name_on_first_use",
    "pending_invitations",
    "practices_of",
    "reopen_person",
    "retire_legacy_link",
]

ACTIVE = "active"
INVITED = "invited"
BLOCKED = "blocked"
SEAT_STATUSES = (INVITED, ACTIVE)
LAST_ADMIN = "a practice needs at least one active admin"
NOT_FOUND = "member not found"
INVITE_ACCEPTED = "invite accepted"
INVITE_DECLINED = "invite declined"
NO_INVITATION = "invitation not found"
NAME_LENGTH = 120
INVITATIONS = SystemActor("bodha-invitations", "Bodha")
MEMBER_LEFT = "member left"
LIVE = PracticeMembership.ended_at.is_(None)
SEAT_HOLDING = (LIVE, PracticeMembership.status.in_(SEAT_STATUSES), PracticeMembership.role != PROVIDER_ROLE)
ACTIVE_MEMBER = (LIVE, PracticeMembership.status == ACTIVE)
OPEN_INVITATION = (PracticeMembership.status == INVITED, LIVE, Practice.status.in_(ACTIVE_PRACTICE_STATUSES))


@dataclass(frozen=True)
class PracticeChoice:
    id: str
    name: str
    role: str


@dataclass(frozen=True)
class Invitation:
    practice_id: str
    practice_name: str
    role: str


@dataclass(frozen=True)
class Terms:
    role: str
    status: str
    invited_by: str | None
    provider_id: str | None
    invited_name: str | None = None


def active_members(practice_id: str, *columns: Any, roles: tuple[str, ...] | None = None) -> Select[Any]:
    query = (
        select(*columns)
        .select_from(User)
        .join(PracticeMembership, PracticeMembership.user_id == User.id)
        .where(PracticeMembership.practice_id == practice_id, *ACTIVE_MEMBER, User.status == ACTIVE)
    )
    return query if roles is None else query.where(PracticeMembership.role.in_(roles))


async def member_names(db: AsyncSession, practice_id: str) -> dict[str, str]:
    rows = await db.execute(
        select(User.id, User.name)
        .join(PracticeMembership, PracticeMembership.user_id == User.id)
        .where(PracticeMembership.practice_id == practice_id)
    )
    return dict(rows.tuples().all())


async def membership_in(db: AsyncSession, user_id: str, practice_id: str) -> PracticeMembership | None:
    return await db.scalar(
        select(PracticeMembership).where(
            PracticeMembership.user_id == user_id, PracticeMembership.practice_id == practice_id
        )
    )


async def live_membership(db: AsyncSession, user_id: str, practice_id: str) -> PracticeMembership:
    found = await membership_in(db, user_id, practice_id)
    if found is None or found.ended_at is not None:
        raise NotFound(NOT_FOUND)
    return found


async def practices_of(db: AsyncSession, user: User) -> list[PracticeChoice]:
    if user.realm == HQ_REALM:
        return []
    rows = await db.execute(
        select(Practice.id, Practice.name, PracticeMembership.role)
        .join(PracticeMembership, PracticeMembership.practice_id == Practice.id)
        .where(PracticeMembership.user_id == user.id, *ACTIVE_MEMBER)
        .order_by(Practice.name, Practice.id)
    )
    return [PracticeChoice(practice_id, name, role) for practice_id, name, role in rows.tuples()]


async def landing_access(db: AsyncSession, user: User, reach: Reach = EVERYWHERE) -> PracticeAccess:
    if user.realm == HQ_REALM:
        return HQ_ACCESS
    order: list[Any] = [PracticeMembership.created_at, PracticeMembership.id]
    if user.last_practice_id:
        order.insert(0, (PracticeMembership.practice_id == user.last_practice_id).desc())
    rows = (
        await db.execute(
            select(PracticeMembership, Practice)
            .join(Practice, Practice.id == PracticeMembership.practice_id)
            .where(PracticeMembership.user_id == user.id, *ACTIVE_MEMBER)
            .order_by(*order)
        )
    ).all()
    opened = [(membership, practice) for membership, practice in rows if reach.opens(practice.id)]
    for membership, practice in opened:
        if await _session_allowed(db, user, membership.role, practice):
            return PracticeAccess(practice, membership)
    if await administered_in_reach(db, user, reach):
        return ORGANIZATION_ACCESS
    if await invited_in_reach(db, user, reach):
        return INVITEE_ACCESS
    if opened:
        await ensure_practice_open(db, user, opened[0][0].role, opened[0][1])
    if rows:
        raise reach.refusal()
    return INVITEE_ACCESS


async def _session_allowed(db: AsyncSession, user: User, role: str, practice: Practice) -> bool:
    try:
        await ensure_practice_open(db, user, role, practice)
    except (Unauthorized, Forbidden):
        return False
    return True


async def ensure_admin_remains(db: AsyncSession, membership: PracticeMembership) -> None:
    if membership.role not in ADMINS or membership.status != ACTIVE or membership.ended_at is not None:
        return
    admins = await db.scalars(
        select(PracticeMembership.id)
        .where(
            PracticeMembership.practice_id == membership.practice_id,
            PracticeMembership.role.in_(ADMINS),
            *ACTIVE_MEMBER,
        )
        .with_for_update()
    )
    if not any(found != membership.id for found in admins.all()):
        raise Conflict(LAST_ADMIN)


async def pending_invitations(db: AsyncSession, user: User) -> list[Invitation]:
    rows = await db.execute(
        select(Practice.id, Practice.name, PracticeMembership.role)
        .join(PracticeMembership, PracticeMembership.practice_id == Practice.id)
        .where(PracticeMembership.user_id == user.id, *OPEN_INVITATION)
        .order_by(PracticeMembership.created_at, PracticeMembership.id)
    )
    return [Invitation(practice_id, name, role) for practice_id, name, role in rows.tuples()]


async def accept_invitation(db: AsyncSession, user: User, practice_id: str, *, client: Client) -> None:
    membership = await _invitation(db, user, practice_id)
    await ensure_practice_open(db, user, membership.role, await db.get(Practice, practice_id))
    membership.status = ACTIVE
    record_practice_access(db, practice_id, user, INVITE_ACCEPTED, detail=membership.role, client=client)
    await db.commit()


def _rename_pending(user: User, name: str) -> None:
    if user.status == INVITED:
        user.name = name[:NAME_LENGTH]


async def name_on_first_use(db: AsyncSession, user: User, name: str | None) -> None:
    if user.status != INVITED:
        return
    if name:
        _rename_pending(user, name)
        return
    typed = list(
        await db.scalars(
            select(PracticeMembership.invited_name).where(
                PracticeMembership.user_id == user.id, PracticeMembership.status == INVITED, LIVE
            )
        )
    )
    if len(typed) == 1:
        _rename_pending(user, typed[0] or user.name)
    elif len(typed) > 1:
        _rename_pending(user, user.email.split("@", 1)[0])


async def accept_linked_invitation(
    db: AsyncSession, user: User, practice_id: str, *, client: Client, name: str | None = None
) -> None:
    membership = await _open_invitation(db, user, practice_id)
    if membership is None:
        await name_on_first_use(db, user, name)
        return
    _rename_pending(user, name or membership.invited_name or user.name)
    membership.status = ACTIVE
    user.last_practice_id = practice_id
    record_practice_access(db, practice_id, user, INVITE_ACCEPTED, detail=membership.role, client=client)


async def decline_invitation(db: AsyncSession, user: User, practice_id: str) -> None:
    membership = await _invitation(db, user, practice_id)
    membership.ended_at = utcnow()
    role = ROLE_TITLES.get(membership.role, membership.role)
    detail = f"{membership.invited_name}, {role}" if membership.invited_name else role
    record_system_access(db, INVITATIONS, practice_id, INVITE_DECLINED, detail=detail)
    await db.commit()


async def _invitation(db: AsyncSession, user: User, practice_id: str) -> PracticeMembership:
    found = await _open_invitation(db, user, practice_id)
    if found is None:
        raise NotFound(NO_INVITATION)
    return found


async def _open_invitation(db: AsyncSession, user: User, practice_id: str) -> PracticeMembership | None:
    return await db.scalar(
        select(PracticeMembership)
        .join(Practice, Practice.id == PracticeMembership.practice_id)
        .where(PracticeMembership.user_id == user.id, PracticeMembership.practice_id == practice_id, *OPEN_INVITATION)
        .with_for_update(of=PracticeMembership)
    )


async def enrol(
    db: AsyncSession,
    person: User,
    practice_id: str,
    role: str,
    *,
    invited_by: str | None,
    provider_id: str | None = None,
) -> PracticeMembership:
    reopen_person(person)
    status = ACTIVE if person.status == ACTIVE else INVITED
    return await _place(db, person, practice_id, Terms(role, status, invited_by, provider_id))


async def invite_to(
    db: AsyncSession,
    person: User,
    practice_id: str,
    role: str,
    *,
    invited_by: str | None,
    invited_name: str | None,
    provider_id: str | None = None,
) -> PracticeMembership:
    reopen_person(person)
    return await _place(db, person, practice_id, Terms(role, INVITED, invited_by, provider_id, invited_name))


async def _place(db: AsyncSession, person: User, practice_id: str, terms: Terms) -> PracticeMembership:
    membership = await membership_in(db, person.id, practice_id)
    if membership is None:
        membership = PracticeMembership(user_id=person.id, practice_id=practice_id)
        db.add(membership)
    membership.role, membership.status, membership.ended_at = terms.role, terms.status, None
    membership.invited_by, membership.provider_id, membership.invited_name = (
        terms.invited_by,
        terms.provider_id,
        terms.invited_name,
    )
    retire_legacy_link(person)
    await db.flush()
    return membership


async def leave_practice(
    db: AsyncSession, authorizer: DriveAuthorizer, user: User, practice_id: str, *, client: Client
) -> None:
    membership = await live_membership(db, user.id, practice_id)
    if membership.status == INVITED:
        raise NotFound(NOT_FOUND)
    await ensure_admin_remains(db, membership)
    membership.ended_at = utcnow()
    retire_legacy_link(user)
    await end_practice_sessions(db, user, practice_id, reason=MEMBER_LEFT, client=client)
    grants = await end_drive_connections(db, practice_id, user_id=user.id)
    record_practice_access(db, practice_id, user, MEMBER_LEFT, detail=membership.role, client=client)
    await db.commit()
    await revoke_grants(authorizer, grants)


def reopen_person(person: User) -> None:
    if person.status == BLOCKED:
        person.status = ACTIVE if person.password_hash else INVITED


def retire_legacy_link(person: User) -> None:
    person.legacy_practice_id = None
