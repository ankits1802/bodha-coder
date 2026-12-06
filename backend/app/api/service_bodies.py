from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.api.bodies import Body
from app.models import BILLING_PROVIDERS, MAX_CHART_RATE_CENTS
from app.models.service_tiers import PRACTICE_TIERS

__all__ = ["PayPalReturnBody", "PaymentChoiceBody", "ServiceTierBody", "TierChoiceBody"]

SETUP_TOKEN_LENGTH = 64
STATE_LENGTH = 2000


class ServiceTierBody(Body):
    tier: Literal[PRACTICE_TIERS]
    rate_cents: int | None = Field(default=None, ge=0, le=MAX_CHART_RATE_CENTS)


class TierChoiceBody(Body):
    tier: Literal[PRACTICE_TIERS]
    provider: Literal[BILLING_PROVIDERS] | None = None


class PaymentChoiceBody(Body):
    provider: Literal[BILLING_PROVIDERS] | None = None


class PayPalReturnBody(Body):
    setup_token: str = Field(min_length=1, max_length=SETUP_TOKEN_LENGTH)
    state: str = Field(min_length=1, max_length=STATE_LENGTH)
