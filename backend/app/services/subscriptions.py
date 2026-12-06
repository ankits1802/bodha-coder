from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider, CheckoutRequest, SubscriptionRef
from app.adapters.paypal_billing import PAYPAL
from app.adapters.stripe_billing import STRIPE
from app.core.calendar import today_in, zone_named
from app.core.config import Settings, get_settings
from app.core.deps import Actor, plan_ended_on
from app.core.errors import Conflict, NotFound
from app.models import Organization, Practice, Subscription
from app.services.audit_log import record_activity
from app.services.paypal_vault import vault_return_url
from app.services.plan_limits import (
    active_provider_count,
    governing_subscription,
    is_live,
    provider_limit,
    subscription_for,
    user_count,
    user_limit,
)
from app.services.plan_notices import plan_ending_soon
from app.services.plans import CATALOG, PlanTerms
from app.services.service_tiers import TIER_CHOSEN, adopt_tier, chart_price, refuse_unoffered_tier, tier_catalog

__all__ = [
    "BILLED_BY_ORGANIZATION",
    "CANCEL_REQUESTED",
    "CHECKOUT_STARTED",
    "MANAGED_BY",
    "MANAGE_ACTIONS",
    "PROVIDER_LABELS",
    "STANDINGS",
    "RATE_ARRANGED",
    "CheckoutChoice",
    "cancel_subscription",
    "checkout_provider",
    "checkout_success_url",
    "choose_tier",
    "keep_cancel_request",
    "manage_link",
    "offered_providers",
    "plan_catalog",
    "plan_overview",
    "refuse_combined_change",
    "refuse_manual_change",
    "standing",
    "standing_of",
    "start_checkout",
    "subscription_ref",
    "subscription_view",
    "terms_view",
]

PLAN_PATH = "/settings/plan"
CHECKOUT_STARTED = "checkout started"
CANCEL_REQUESTED = "subscription cancel requested"
PROVIDER_LABELS = {"stripe": "Stripe", "paypal": "PayPal"}
MANAGED_BY = {"stripe": "portal", "paypal": "cancel"}
ENDED_STATUSES = ("canceled", "expired")
STANDINGS = ("trial", "active", "past_due", "canceling", "canceled", "ended", "managed")
MANAGE_ACTIONS = ("portal", "cancel")
BILLED_BY_ORGANIZATION = "this practice is billed through its organization"
RATE_ARRANGED = "this practice's rate per chart was arranged with Bodha; ask Bodha to change its tier"
CHOOSE_AT_CHECKOUT = "choose a tier when you subscribe"
CHECKOUT_PROVIDERS = (STRIPE, PAYPAL)


@dataclass(frozen=True)
class CheckoutChoice:
    tier: str
    provider: str | None = None


def offered_providers(providers: Mapping[str, BillingProvider]) -> list[str]:
    return [name for name in CHECKOUT_PROVIDERS if name in providers]


def checkout_provider(providers: Mapping[str, BillingProvider], name: str | None = None) -> BillingProvider:
    offered = offered_providers(providers)
    chosen = name or (offered[0] if offered else None)
    if chosen is None or chosen not in offered:
        raise NotFound("that payment method is not available")
    return providers[chosen]


def checkout_success_url(provider: BillingProvider, plan_url: str, owner: str, tier: str | None) -> str:
    if provider.name == PAYPAL:
        return vault_return_url(plan_url, owner, tier)
    return f"{plan_url}?checkout=done"


def plan_catalog(settings: Settings, offered: list[str]) -> dict[str, Any]:
    return {
        "plans": [terms_view(terms) for terms in CATALOG.values()],
        "tiers": tier_catalog(),
        "providers": offered,
        "trial_days": settings.trial_days,
    }


def standing(practice: Practice, subscription: Subscription | None) -> str:
    return standing_of(subscription, ended=plan_ended_on(practice) is not None, trial=practice.status == "trial")


def standing_of(subscription: Subscription | None, *, ended: bool, trial: bool) -> str:
    if subscription is not None and subscription.status == "past_due":
        return "past_due"
    if subscription is not None and is_live(subscription):
        return "canceling" if subscription.cancel_at_period_end else "active"
    if subscription is not None and subscription.status in ENDED_STATUSES:
        return "canceled"
    if ended:
        return "ended"
    return "trial" if trial else "managed"


async def plan_overview(db: AsyncSession, practice: Practice) -> dict[str, Any]:
    subscription = await governing_subscription(db, practice)
    zone = zone_named(practice.time_zone)
    today = today_in(zone)
    trial_left = (practice.renews_on - today).days if practice.status == "trial" and practice.renews_on else None
    return {
        "plan": practice.plan,
        "standing": standing(practice, subscription),
        "renews_on": practice.renews_on.isoformat() if practice.renews_on else None,
        "trial_days_left": max(0, trial_left) if trial_left is not None else None,
        "ending_soon": not is_live(subscription) and plan_ending_soon(practice.renews_on, today),
        "users": await user_count(db, practice.id),
        "user_limit": user_limit(practice, subscription),
        "providers": await active_provider_count(db, practice.id),
        "provider_limit": provider_limit(practice),
        "subscription": subscription_view(subscription, zone) if subscription else None,
        **await _payer(db, practice),
    }


async def _payer(db: AsyncSession, practice: Practice) -> dict[str, Any]:
    if not practice.combined_billing or practice.organization_id is None:
        return {}
    organization = await db.get_one(Organization, practice.organization_id)
    return {"organization": {"id": organization.id, "name": organization.name}}


async def start_checkout(
    db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider], choice: CheckoutChoice
) -> str:
    practice, settings = actor.own_practice, get_settings()
    if practice.combined_billing:
        raise Conflict(BILLED_BY_ORGANIZATION)
    _refuse_arranged_rate(practice, choice.tier)
    refuse_unoffered_tier(practice, choice.tier)
    provider = checkout_provider(providers, choice.provider)
    stored = await subscription_for(db, practice.id)
    if is_live(stored):
        raise Conflict("this practice already has a subscription")
    price = chart_price(practice, choice.tier)
    known_customer = stored.customer_id if stored is not None and stored.provider == provider.name else None
    plan_url = f"{settings.app_url}{PLAN_PATH}"
    request = CheckoutRequest(
        practice_id=practice.id,
        prices=(price,),
        email=actor.user.email,
        customer_id=known_customer,
        success_url=checkout_success_url(provider, plan_url, f"practice:{practice.id}", choice.tier),
        cancel_url=f"{plan_url}?checkout=cancelled",
        tier=choice.tier,
    )
    url = await provider.checkout_url(request)
    detail = f"{provider.name} {price.tier}, {price.rate_cents} cents per chart"
    record_activity(db, actor, CHECKOUT_STARTED, practice_id=practice.id, detail=detail)
    await db.commit()
    return url


async def choose_tier(db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider], tier: str) -> None:
    practice = actor.own_practice
    if practice.combined_billing:
        raise Conflict(BILLED_BY_ORGANIZATION)
    _refuse_arranged_rate(practice, tier)
    refuse_unoffered_tier(practice, tier)
    stored = await subscription_for(db, practice.id)
    provider = providers.get(stored.provider) if stored is not None else None
    if stored is None or not is_live(stored) or provider is None:
        raise Conflict(CHOOSE_AT_CHECKOUT)
    if tier == practice.service_tier:
        return
    await provider.cover_price(stored.subscription_id, chart_price(practice, tier))
    adopt_tier(db, actor, practice, tier, rate_cents=None, action=TIER_CHOSEN)
    await db.commit()


def _refuse_arranged_rate(practice: Practice, tier: str) -> None:
    if practice.chart_rate_cents is not None and tier != practice.service_tier:
        raise Conflict(RATE_ARRANGED)


async def manage_link(db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider]) -> str:
    stored, provider = await _managed(db, actor, providers)
    return await provider.manage_url(subscription_ref(stored), return_url=f"{get_settings().app_url}{PLAN_PATH}")


async def cancel_subscription(db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider]) -> None:
    stored, provider = await _managed(db, actor, providers)
    if not is_live(stored):
        raise Conflict("this subscription has already ended")
    if stored.cancel_at_period_end:
        raise Conflict("this subscription already ends at the end of its period")
    await provider.cancel_at_period_end(subscription_ref(stored))
    keep_cancel_request(provider, stored)
    record_activity(
        db, actor, CANCEL_REQUESTED, practice_id=stored.practice_id, detail=f"{stored.provider} {stored.plan}"
    )
    await db.commit()


def keep_cancel_request(provider: BillingProvider, row: Subscription) -> None:
    if not provider.keeps_state:
        row.cancel_at_period_end = True


def subscription_ref(row: Subscription) -> SubscriptionRef:
    return SubscriptionRef(row.subscription_id, row.customer_id)


def refuse_combined_change(practice: Practice) -> None:
    if practice.combined_billing:
        raise Conflict(f"{BILLED_BY_ORGANIZATION}; change the organization's plan instead")


def refuse_manual_change(subscription: Subscription | None) -> None:
    if subscription is not None and is_live(subscription):
        label = PROVIDER_LABELS[subscription.provider]
        raise Conflict(f"this practice pays through {label}; its plan and renewal follow the subscription")


async def _managed(
    db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider]
) -> tuple[Subscription, BillingProvider]:
    stored = await subscription_for(db, actor.practice_id)
    provider = providers.get(stored.provider) if stored is not None else None
    if stored is None or provider is None:
        raise NotFound("this practice has no subscription to manage")
    return stored, provider


def terms_view(terms: PlanTerms) -> dict[str, Any]:
    return {
        "key": terms.key,
        "pricing": terms.pricing,
        "max_users": terms.max_users,
        "max_providers": terms.max_providers,
    }


def subscription_view(row: Subscription, zone: ZoneInfo) -> dict[str, Any]:
    return {
        "provider": row.provider,
        "interval": row.interval,
        "status": row.status,
        "cancel_at_period_end": row.cancel_at_period_end,
        "current_period_end": row.current_period_end.astimezone(zone).date().isoformat()
        if row.current_period_end
        else None,
        "managed_by": MANAGED_BY[row.provider],
    }
