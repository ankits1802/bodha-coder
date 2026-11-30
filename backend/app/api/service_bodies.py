from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.api.bodies import Body
from app.models import MAX_CHART_RATE_CENTS, SERVICE_TIERS

__all__ = ["ServiceTierBody", "TierChoiceBody"]


class ServiceTierBody(Body):
    tier: Literal[SERVICE_TIERS]
    rate_cents: int | None = Field(default=None, ge=0, le=MAX_CHART_RATE_CENTS)


class TierChoiceBody(Body):
    tier: Literal[SERVICE_TIERS]
