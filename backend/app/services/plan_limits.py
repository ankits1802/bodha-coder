from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.models import CLOSED_STATUSES, Practice, PracticeMembership, Provider, Subscription
from app.services.memberships import SEAT_HOLDING
from app.services.plans import plan_terms

__all__ = [
    "LIVE_STATUSES",
    "active_provider_count",
    "combined_provider_count",
    "ensure_provider_room",
    "ensure_user_room",
    "governing_subscription",
    "is_live",
    "organization_subscription",
    "paying_subscription",
    "provider_limit",
    "subscription_for",
    "user_count",
    "user_limit",
]

LIVE_STATUSES = ("active", "past_due")
ROOM_TERMS = ("plan", "seats", "combined_billing", "organization_id")


def is_live(subscription: Subscription | None) -> bool:
    return subscription is not None and subscription.status in LIVE_STATUSES


async def subscription_for(db: AsyncSession, practice_id: str, *, lock: bool = False) -> Subscription | None:
    query = select(Subscription).where(Subscription.practice_id == practice_id)
    return await db.scalar(query.with_for_update() if lock else query)


async def organization_subscription(
    db: AsyncSession, organization_id: str, *, lock: bool = False
) -> Subscription | None:
    query = select(Subscription).where(Subscription.organization_id == organization_id)
    return await db.scalar(query.with_for_update() if lock else query)


async def governing_subscription(db: AsyncSession, practice: Practice) -> Subscription | None:
    if practice.combined_billing and practice.organization_id is not None:
        return await organization_subscription(db, practice.organization_id)
    return await subscription_for(db, practice.id)


async def paying_subscription(db: AsyncSession, practice: Practice, *, on: date) -> Subscription | None:
    governing = await governing_subscription(db, practice)
    paid_until = practice.organization_pays_until
    if is_live(governing) or practice.organization_id is None or paid_until is None or on > paid_until:
        return governing
    return await organization_subscription(db, practice.organization_id)


async def active_provider_count(db: AsyncSession, practice_id: str) -> int:
    found = await db.scalar(
        select(func.count()).select_from(Provider).where(Provider.practice_id == practice_id, Provider.active.is_(True))
    )
    return found or 0


async def combined_provider_count(db: AsyncSession, organization_id: str) -> int:
    found = await db.scalar(
        select(func.count())
        .select_from(Provider)
        .join(Practice, Practice.id == Provider.practice_id)
        .where(
            Practice.organization_id == organization_id,
            Practice.combined_billing.is_(True),
            Practice.status.not_in(CLOSED_STATUSES),
            Provider.active.is_(True),
        )
    )
    return found or 0


async def user_count(db: AsyncSession, practice_id: str) -> int:
    found = await db.scalar(
        select(func.count())
        .select_from(PracticeMembership)
        .where(PracticeMembership.practice_id == practice_id, *SEAT_HOLDING)
    )
    return found or 0


def user_limit(practice: Practice, subscription: Subscription | None) -> int | None:
    plan_users = plan_terms(practice.plan).max_users
    if is_live(subscription):
        return plan_users
    return practice.seats if plan_users is None else min(plan_users, practice.seats)


def provider_limit(practice: Practice) -> int | None:
    return plan_terms(practice.plan).max_providers


async def ensure_user_room(db: AsyncSession, practice: Practice) -> None:
    await _hold_room(db, practice)
    terms = plan_terms(practice.plan)
    used = await user_count(db, practice.id)
    if terms.max_users is not None and used >= terms.max_users:
        raise Conflict(f"the {terms.name} plan allows up to {terms.max_users} users")
    if not is_live(await governing_subscription(db, practice)) and used >= practice.seats:
        raise Conflict("all seats are in use")


async def ensure_provider_room(db: AsyncSession, practice: Practice, adding: int) -> None:
    if adding < 1:
        return
    await _hold_room(db, practice)
    terms = plan_terms(practice.plan)
    if terms.max_providers is None:
        return
    if await active_provider_count(db, practice.id) + adding > terms.max_providers:
        raise Conflict(f"the {terms.name} plan allows up to {terms.max_providers} active providers")


async def _hold_room(db: AsyncSession, practice: Practice) -> None:
    await db.refresh(practice, ROOM_TERMS, with_for_update={"key_share": True})
