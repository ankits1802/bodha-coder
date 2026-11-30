from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider, ProcessorSubscription, VaultBilling, VaultedPayment
from app.adapters.paypal_billing import PAYPAL
from app.core.calendar import day_bounds, month_bounds, month_of, zone_named
from app.core.deps import Actor
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.core.security import TokenError, issue_token, read_token
from app.models import Organization, Practice, utcnow
from app.services.audit_log import record_activity
from app.services.organization_billing import ORGANIZATION_ZONE, combined_practices
from app.services.plan_limits import is_live, organization_subscription, subscription_for
from app.services.subscription_events import apply_subscription

__all__ = [
    "PAYPAL_RETURN",
    "PAYPAL_SAVED",
    "confirm_organization_vault",
    "confirm_practice_vault",
    "next_period_end",
    "vault_provider",
    "vault_return_url",
]

PAYPAL_RETURN = "paypal"
PAYPAL_SAVED = "paypal account saved"
STATE_TYPE = "paypal-vault"
STATE_MINUTES = 180
PRACTICE_OWNER = "practice:"
ORGANIZATION_OWNER = "organization:"
STALE_RETURN = "this PayPal return has expired; subscribe again"
OTHER_OWNER = "this PayPal return belongs to another account"
NOT_SET_UP = "PayPal is not set up"


def vault_return_url(plan_url: str, owner: str, tier: str | None) -> str:
    state = issue_token(STATE_TYPE, owner, STATE_MINUTES, tier=tier)
    return f"{plan_url}?{urlencode({'checkout': PAYPAL_RETURN, 'state': state})}"


def vault_provider(providers: Mapping[str, BillingProvider]) -> VaultBilling:
    found = providers.get(PAYPAL)
    if not isinstance(found, VaultBilling):
        raise NotFound(NOT_SET_UP)
    return found


def next_period_end(after: datetime, zone: ZoneInfo) -> datetime:
    local_day = after.astimezone(zone).date()
    next_month = month_bounds(month_of(local_day))[1]
    return day_bounds(next_month, zone)[0]


async def confirm_practice_vault(
    db: AsyncSession, actor: Actor, providers: Mapping[str, BillingProvider], *, setup_token: str, state: str
) -> None:
    practice = actor.own_practice
    claims = _claims(state, f"{PRACTICE_OWNER}{practice.id}")
    if is_live(await subscription_for(db, practice.id)):
        return
    vaulted = await vault_provider(providers).vault_payment(setup_token)
    tier = claims.get("tier") or practice.service_tier
    opened = _opened(vaulted, _zone(practice), practice_id=practice.id, tiers=(tier,), tier=tier)
    await apply_subscription(db, PAYPAL, opened, payment=None, now=utcnow())
    record_activity(db, actor, PAYPAL_SAVED, practice_id=practice.id, detail=f"paypal {tier}")
    await db.commit()


async def confirm_organization_vault(
    db: AsyncSession,
    actor: Actor,
    organization: Organization,
    providers: Mapping[str, BillingProvider],
    *,
    setup_token: str,
    state: str,
) -> None:
    _claims(state, f"{ORGANIZATION_OWNER}{organization.id}")
    if is_live(await organization_subscription(db, organization.id)):
        return
    practices = await combined_practices(db, organization.id)
    if not practices:
        raise Conflict("move a practice into combined billing first")
    vaulted = await vault_provider(providers).vault_payment(setup_token)
    tiers = tuple(dict.fromkeys(practice.service_tier for practice in practices))
    opened = _opened(vaulted, ORGANIZATION_ZONE, organization_id=organization.id, tiers=tiers, tier=None)
    await apply_subscription(db, PAYPAL, opened, payment=None, now=utcnow())
    record_activity(db, actor, PAYPAL_SAVED, practice_id=None, detail=f"{organization.name}: paypal")
    await db.commit()


def _claims(state: str, owner: str) -> dict[str, Any]:
    try:
        claims = read_token(state, STATE_TYPE)
    except TokenError as error:
        raise Invalid(STALE_RETURN) from error
    if claims.get("sub") != owner:
        raise Forbidden(OTHER_OWNER)
    return claims


def _zone(practice: Practice) -> ZoneInfo:
    return zone_named(practice.time_zone)


def _opened(
    vaulted: VaultedPayment,
    zone: ZoneInfo,
    *,
    tiers: tuple[str, ...],
    tier: str | None,
    practice_id: str | None = None,
    organization_id: str | None = None,
) -> ProcessorSubscription:
    return ProcessorSubscription(
        subscription_id=vaulted.payment_token,
        customer_id=vaulted.customer_id,
        practice_id=practice_id,
        organization_id=organization_id,
        status="active",
        current_period_end=next_period_end(utcnow(), zone),
        cancel_at_period_end=False,
        chart_tiers=tiers,
        tier=tier,
    )
