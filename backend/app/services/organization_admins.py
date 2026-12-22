from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.google_drive_auth import DriveAuthorizer
from app.adapters.messenger import Messenger
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import PRACTICE_REALM, Organization, OrganizationMembership, User, utcnow
from app.services.account_lookup import account_by_email, email_in_use, hold_email
from app.services.audit_log import record_activity
from app.services.drive_connections import revoke_grants
from app.services.hq_organizations import hq_organization
from app.services.memberships import BLOCKED, INVITED
from app.services.organization_access import end_self_given_access, tell_practice_admins
from app.services.team import EMAIL_TAKEN, send_invite

__all__ = [
    "ORGANIZATION_ADMIN_ADDED",
    "ORGANIZATION_ADMIN_REMOVED",
    "ORGANIZATION_INVITE_RESENT",
    "add_organization_admin",
    "remove_organization_admin",
    "resend_organization_invite",
]

ORGANIZATION_ADMIN_ADDED = "organization admin added"
ORGANIZATION_ADMIN_REMOVED = "organization admin removed"
ORGANIZATION_INVITE_RESENT = "organization admin invite resent"
ADMIN_NOT_FOUND = "organization admin not found"
NOT_PENDING = "only pending invitations can be resent"
ADMIN_ROLE = "admin"
ACCOUNT_ROLE = "viewer"
ALREADY_ADMIN = "this person is already an admin of the organization"
BLOCKED_ACCOUNT = "this account is blocked"


async def add_organization_admin(
    db: AsyncSession, messenger: Messenger, actor: Actor, organization_id: str, *, name: str, email: str, reason: str
) -> User:
    address = await hold_email(db, email)
    organization = await hq_organization(db, organization_id)
    person = await _admin_account(db, name=name, address=address)
    membership = await _membership(db, person.id, organization.id)
    if membership is not None and membership.ended_at is None:
        raise Conflict(ALREADY_ADMIN)
    if membership is None:
        membership = OrganizationMembership(user_id=person.id, organization_id=organization.id, role=ADMIN_ROLE)
        db.add(membership)
    membership.ended_at, membership.added_by, membership.role = None, actor.user.id, ADMIN_ROLE
    detail = f"{person.name} in {organization.name}: {reason}"
    record_activity(db, actor, ORGANIZATION_ADMIN_ADDED, practice_id=None, detail=detail)
    if person.status == INVITED:
        await send_invite(db, messenger, person, team_name=organization.name)
        await db.commit()
        return person
    await db.commit()
    await _send_appointed(messenger, person, organization)
    return person


async def _admin_account(db: AsyncSession, *, name: str, address: str) -> User:
    person = await account_by_email(db, address, (PRACTICE_REALM,))
    if person is None:
        if await email_in_use(db, address, PRACTICE_REALM):
            raise Conflict(EMAIL_TAKEN)
        person = User(email=address, name=name.strip(), role=ACCOUNT_ROLE, status=INVITED)
        db.add(person)
        await db.flush()
    if person.status == BLOCKED:
        raise Conflict(BLOCKED_ACCOUNT)
    return person


async def _send_appointed(messenger: Messenger, person: User, organization: Organization) -> None:
    await messenger.email(
        person.email,
        subject=f"You're an admin of {organization.name}",
        body=(
            f"{person.name}, Bodha HQ made you an admin of {organization.name} on Bodha Assure. "
            f"Sign in: {get_settings().app_url}/sign-in"
        ),
    )


async def remove_organization_admin(
    db: AsyncSession,
    messenger: Messenger,
    actor: Actor,
    organization_id: str,
    user_id: str,
    *,
    authorizer: DriveAuthorizer,
) -> None:
    organization = await hq_organization(db, organization_id)
    membership, person = await _live_admin(db, organization, user_id)
    membership.ended_at = utcnow()
    ended = await end_self_given_access(db, actor, organization, person)
    record_activity(
        db, actor, ORGANIZATION_ADMIN_REMOVED, practice_id=None, detail=f"{person.name} from {organization.name}"
    )
    await db.commit()
    await revoke_grants(authorizer, ended.drive_grants)
    await tell_practice_admins(db, messenger, ended.practices, person, organization)


async def resend_organization_invite(
    db: AsyncSession, messenger: Messenger, actor: Actor, organization_id: str, user_id: str
) -> None:
    organization = await hq_organization(db, organization_id)
    _, person = await _live_admin(db, organization, user_id)
    if person.status != INVITED:
        raise Conflict(NOT_PENDING)
    await send_invite(db, messenger, person, team_name=organization.name)
    detail = f"{person.name} for {organization.name}"
    record_activity(db, actor, ORGANIZATION_INVITE_RESENT, practice_id=None, detail=detail)
    await db.commit()


async def _live_admin(
    db: AsyncSession, organization: Organization, user_id: str
) -> tuple[OrganizationMembership, User]:
    membership = await _membership(db, user_id, organization.id)
    person = await db.get(User, user_id)
    if membership is None or membership.ended_at is not None or person is None:
        raise NotFound(ADMIN_NOT_FOUND)
    return membership, person


async def _membership(db: AsyncSession, user_id: str, organization_id: str) -> OrganizationMembership | None:
    return await db.scalar(
        select(OrganizationMembership)
        .where(OrganizationMembership.user_id == user_id, OrganizationMembership.organization_id == organization_id)
        .with_for_update()
    )
