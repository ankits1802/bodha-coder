from __future__ import annotations

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import DomainClaim, User
from app.services.domain_claims import ClaimScope
from app.services.email_domains import domain_of
from app.services.memberships import active_members
from app.services.sso_policy import owner_practice_ids
from app.services.user_sessions import end_practice_sessions

__all__ = ["REQUIRED_NOW", "end_covered_sessions"]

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
