from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ACTIVE_PRACTICE_STATUSES, INVITED_MEMBERSHIP, ORGANIZATION_ADMIN
from app.core.errors import OwnSignInRequired
from app.models import (
    PRACTICE_REALM,
    Organization,
    OrganizationMembership,
    Practice,
    PracticeMembership,
    SsoConnection,
    User,
)
from app.models.organizations import ACTIVE_ORGANIZATION
from app.services.sso_policy import SsoRequired, opened_by, route_for_email

__all__ = ["EVERYWHERE", "OWN_SIGN_IN", "Reach", "administered_in_reach", "invited_in_reach", "reach_of"]

OWN_SIGN_IN = (
    "this practice needs your own sign-in; sign out, then sign in with your password or Google, Microsoft or Yahoo"
)


@dataclass(frozen=True)
class Reach:
    connection_id: str | None = None
    practices: frozenset[str] = frozenset()
    organization_id: str | None = None

    def opens(self, practice_id: str) -> bool:
        return (practice_id in self.practices) == (self.connection_id is not None)

    def opens_organization(self, organization_id: str) -> bool:
        return (organization_id == self.organization_id) == (self.connection_id is not None)

    def ensure_opens(self, practice_id: str) -> None:
        if not self.opens(practice_id):
            raise self.refusal()

    def refusal(self) -> OwnSignInRequired | SsoRequired:
        return OwnSignInRequired(OWN_SIGN_IN) if self.connection_id is not None else SsoRequired()


EVERYWHERE = Reach()


async def reach_of(db: AsyncSession, user: User, connection_id: str | None) -> Reach:
    if connection_id is not None:
        connection = await db.get(SsoConnection, connection_id)
        if connection is None or connection.removed_at is not None:
            return Reach(connection_id)
        return Reach(connection_id, frozenset(await opened_by(db, connection)), connection.organization_id)
    if user.realm != PRACTICE_REALM:
        return EVERYWHERE
    route = await route_for_email(db, user.email)
    if route is None or not route.covers(user):
        return EVERYWHERE
    return Reach(None, frozenset(await opened_by(db, route.connection)), route.connection.organization_id)


async def administered_in_reach(db: AsyncSession, user: User, reach: Reach) -> bool:
    found = await db.scalars(
        select(OrganizationMembership.organization_id)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.role == ORGANIZATION_ADMIN,
            OrganizationMembership.ended_at.is_(None),
            Organization.status == ACTIVE_ORGANIZATION,
        )
    )
    return any(reach.opens_organization(organization_id) for organization_id in found)


async def invited_in_reach(db: AsyncSession, user: User, reach: Reach) -> bool:
    found: Iterable[str] = await db.scalars(
        select(PracticeMembership.practice_id)
        .join(Practice, Practice.id == PracticeMembership.practice_id)
        .where(
            PracticeMembership.user_id == user.id,
            PracticeMembership.status == INVITED_MEMBERSHIP,
            PracticeMembership.ended_at.is_(None),
            Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
        )
    )
    return any(reach.opens(practice_id) for practice_id in found)
