from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.saml_metadata import ServiceProvider
from app.core.config import get_settings
from app.core.deps import ACTIVE_PRACTICE_STATUSES, ORGANIZATION_ADMIN
from app.core.errors import Forbidden
from app.models import (
    CLOSED_STATUSES,
    PRACTICE_REALM,
    DomainClaim,
    Organization,
    OrganizationMembership,
    Practice,
    PracticeMembership,
    SsoConnection,
    SsoVersion,
    User,
)
from app.services.email_domains import domain_of, is_public_domain

__all__ = [
    "SSO_REQUIRED",
    "SsoRequired",
    "SsoRoute",
    "connection_for_claim",
    "current_version",
    "ensure_password_allowed",
    "ensure_service_allowed",
    "opened_by",
    "owner_practice_ids",
    "requires_sso",
    "route_for_email",
    "service_provider",
    "signs_in_with_sso",
    "works_elsewhere",
]

SSO_REQUIRED = "your organization signs in with single sign-on"
ACTIVE_ORGANIZATION = "active"
SAML_PATH = "/api/auth/saml/{connection_id}"


class SsoRequired(Forbidden):
    code = "sso_required"

    def __init__(self) -> None:
        super().__init__(SSO_REQUIRED)


@dataclass(frozen=True)
class SsoRoute:
    connection: SsoConnection
    version: SsoVersion
    claim: DomainClaim

    @property
    def required(self) -> bool:
        return self.version.required

    def keeps_password(self, user: User | None) -> bool:
        return user is not None and user.id in self.version.break_glass

    def covers(self, user: User | None) -> bool:
        return self.required and not self.keeps_password(user)


def service_provider(connection_id: str) -> ServiceProvider:
    base = get_settings().app_url.rstrip("/") + SAML_PATH.format(connection_id=connection_id)
    return ServiceProvider(entity_id=f"{base}/metadata", acs_url=f"{base}/acs")


async def current_version(db: AsyncSession, connection_id: str) -> SsoVersion | None:
    return await db.scalar(
        select(SsoVersion).where(SsoVersion.connection_id == connection_id).order_by(SsoVersion.version.desc()).limit(1)
    )


async def connection_for_claim(db: AsyncSession, claim: DomainClaim) -> SsoConnection | None:
    owner = (
        SsoConnection.organization_id == claim.organization_id
        if claim.organization_id is not None
        else SsoConnection.practice_id == claim.practice_id
    )
    return await db.scalar(select(SsoConnection).where(owner, SsoConnection.removed_at.is_(None)))


async def owner_practice_ids(db: AsyncSession, *, practice_id: str | None, organization_id: str | None) -> list[str]:
    if organization_id is None:
        return [practice_id] if practice_id else []
    rows = await db.scalars(
        select(Practice.id)
        .where(Practice.organization_id == organization_id, Practice.status.not_in(CLOSED_STATUSES))
        .order_by(Practice.name, Practice.id)
    )
    return list(rows.all())


async def route_for_email(db: AsyncSession, email: str) -> SsoRoute | None:
    domain = domain_of(email)
    if domain is None or is_public_domain(domain):
        return None
    claim = await db.scalar(
        select(DomainClaim).where(
            DomainClaim.domain == domain, DomainClaim.verified_at.is_not(None), DomainClaim.released_at.is_(None)
        )
    )
    if claim is None or not await _owner_open(db, claim):
        return None
    connection = await connection_for_claim(db, claim)
    version = await current_version(db, connection.id) if connection is not None else None
    if connection is None or version is None or claim.id not in version.claim_ids:
        return None
    return SsoRoute(connection, version, claim)


async def signs_in_with_sso(db: AsyncSession, user: User, *, practice_id: str | None = None) -> bool:
    if user.realm != PRACTICE_REALM:
        return False
    route = await route_for_email(db, user.email)
    if route is None or not route.covers(user):
        return False
    return practice_id in await opened_by(db, route.connection) or not await works_elsewhere(db, user, route.connection)


async def works_elsewhere(db: AsyncSession, user: User, connection: SsoConnection) -> bool:
    in_practice = exists().where(
        PracticeMembership.user_id == user.id,
        PracticeMembership.ended_at.is_(None),
        PracticeMembership.practice_id.not_in(await opened_by(db, connection)),
        PracticeMembership.practice_id == Practice.id,
        Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
    )
    in_organization = exists().where(
        OrganizationMembership.user_id == user.id,
        OrganizationMembership.role == ORGANIZATION_ADMIN,
        OrganizationMembership.ended_at.is_(None),
        OrganizationMembership.organization_id.is_distinct_from(connection.organization_id),
        OrganizationMembership.organization_id == Organization.id,
        Organization.status == ACTIVE_ORGANIZATION,
    )
    return bool(await db.scalar(select(or_(in_practice, in_organization))))


async def opened_by(db: AsyncSession, connection: SsoConnection) -> list[str]:
    return await owner_practice_ids(db, practice_id=connection.practice_id, organization_id=connection.organization_id)


async def ensure_password_allowed(db: AsyncSession, email: str, user: User | None) -> SsoRoute | None:
    if user is not None and user.realm != PRACTICE_REALM:
        return None
    route = await route_for_email(db, email)
    if (
        route is not None
        and route.covers(user)
        and (user is None or not await works_elsewhere(db, user, route.connection))
    ):
        raise SsoRequired()
    return route


async def requires_sso(db: AsyncSession, email: str) -> bool:
    route = await route_for_email(db, email)
    return route is not None and route.required


async def ensure_service_allowed(db: AsyncSession, email: str, user: User | None = None) -> None:
    route = await route_for_email(db, email)
    if route is None or not route.required:
        return
    if user is None or route.keeps_password(user) or not await works_elsewhere(db, user, route.connection):
        raise SsoRequired()


async def _owner_open(db: AsyncSession, claim: DomainClaim) -> bool:
    if claim.organization_id is not None:
        organization = await db.get(Organization, claim.organization_id)
        return organization is not None and organization.status == ACTIVE_ORGANIZATION
    practice = await db.get(Practice, claim.practice_id)
    return practice is not None and practice.status in ACTIVE_PRACTICE_STATUSES
