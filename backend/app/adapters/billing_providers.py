from __future__ import annotations

from app.adapters.billing_contract import BillingProvider
from app.adapters.stripe_billing import STRIPE, StripeBilling, StripeSdk
from app.core.config import Settings

__all__ = ["PROVIDER_NAMES", "build_billing_providers"]

PROVIDER_NAMES = (STRIPE,)


def build_billing_providers(settings: Settings) -> dict[str, BillingProvider]:
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        return {}
    api = StripeSdk(settings.stripe_secret_key.get_secret_value())
    billing = StripeBilling(
        api,
        webhook_secret=settings.stripe_webhook_secret.get_secret_value(),
        portal_configuration=settings.stripe_portal_configuration,
    )
    return {STRIPE: billing}
