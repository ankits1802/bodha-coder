from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider, ProcessorSubscription, SubscriptionRef
from app.models import Organization, Practice, Subscription
from app.services.audit_log import record_activity
from app.services.plan_limits import LIVE_STATUSES, is_live, organization_subscription, subscription_for

__all__ = ["SECOND_CANCELED", "refuse_second"]

SECOND_CANCELED = "second subscription canceled"
ENDED = "canceled"


async def refuse_second(db: AsyncSession, provider: BillingProvider, state: ProcessorSubscription) -> bool:
    if state.status not in LIVE_STATUSES:
        return False
    stored = await _stored(db, state)
    if stored is None or not is_live(stored) or stored.subscription_id == state.subscription_id:
        return False
    if stored.provider == provider.name and await _ended_since(provider, stored):
        stored.status = ENDED
        return False
    await provider.cancel_now(SubscriptionRef(state.subscription_id, state.customer_id))
    detail = f"{provider.name} {state.subscription_id}; {stored.provider} {stored.subscription_id} goes on"
    record_activity(db, None, SECOND_CANCELED, practice_id=stored.practice_id, detail=detail)
    return True


async def _stored(db: AsyncSession, state: ProcessorSubscription) -> Subscription | None:
    if state.organization_id is not None:
        await db.get(Organization, state.organization_id, with_for_update=True)
        return await organization_subscription(db, state.organization_id, lock=True)
    if state.practice_id is not None:
        await db.get(Practice, state.practice_id, with_for_update=True)
        return await subscription_for(db, state.practice_id, lock=True)
    return None


async def _ended_since(provider: BillingProvider, stored: Subscription) -> bool:
    return (await provider.subscription(stored.subscription_id)).status not in LIVE_STATUSES
