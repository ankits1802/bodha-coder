from typing import Literal

from app.api.responses.auth import ServiceTier
from app.api.responses.base import Omittable, View
from app.models import BILLING_INTERVALS, BILLING_PROVIDERS, DEFAULT_CHECKS, SUBSCRIPTION_STATUSES
from app.services.plans import PLAN_KEYS, PRICINGS
from app.services.subscriptions import MANAGE_ACTIONS, STANDINGS

__all__ = [
    "BillingInterval",
    "BillingProviderName",
    "PayerOrganization",
    "PlanCatalog",
    "PlanKey",
    "PlanStatus",
    "PlanSubscription",
    "PlanTerms",
    "PlanTier",
    "RedirectLink",
    "ServiceUsage",
    "TierRates",
]

PlanKey = Literal[PLAN_KEYS]
BillingProviderName = Literal[BILLING_PROVIDERS]
BillingInterval = Literal[BILLING_INTERVALS]
CheckKey = Literal[tuple(DEFAULT_CHECKS)]


class PlanTerms(View):
    key: PlanKey
    pricing: Literal[PRICINGS]
    max_users: int | None
    max_providers: int | None


class PlanTier(View):
    tier: ServiceTier
    rate_cents: int
    checks: list[CheckKey]
    asks_providers: bool


class PlanCatalog(View):
    plans: list[PlanTerms]
    tiers: list[PlanTier]
    providers: list[BillingProviderName]
    trial_days: int


class PlanSubscription(View):
    provider: BillingProviderName
    interval: BillingInterval
    status: Literal[SUBSCRIPTION_STATUSES]
    cancel_at_period_end: bool
    current_period_end: str | None
    managed_by: Literal[MANAGE_ACTIONS]


class PayerOrganization(View):
    id: str
    name: str


class TierRates(View):
    coding: int
    complete: int


class ServiceUsage(View):
    tier: ServiceTier
    rate_cents: int
    default_rate_cents: int
    custom_rate: bool
    enterprise: bool
    month: str
    charts: int
    amount_cents: int


class PlanStatus(View):
    plan: PlanKey
    standing: Literal[STANDINGS]
    renews_on: str | None
    trial_days_left: int | None
    ending_soon: bool
    users: int
    user_limit: int | None
    providers: int
    provider_limit: int | None
    subscription: PlanSubscription | None
    service: ServiceUsage
    organization: Omittable[PayerOrganization] = None


class RedirectLink(View):
    url: str
