from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from app.core.errors import AppError, Unavailable

__all__ = [
    "CHARGE_COMPLETED",
    "CHARGE_DECLINED",
    "CHARGE_OUTCOMES",
    "CHARGE_PENDING",
    "PAYMENT_FAILED",
    "PAYMENT_SUCCEEDED",
    "BillingProvider",
    "BillingUnavailable",
    "ChargeRequest",
    "ChargeResult",
    "ChartPrice",
    "ChartRead",
    "CheckoutRequest",
    "ProcessorEvent",
    "PriceNotReady",
    "ProcessorSubscription",
    "SubscriptionRef",
    "VaultBilling",
    "VaultedPayment",
    "WebhookRefused",
]

PAYMENT_SUCCEEDED = "succeeded"
PAYMENT_FAILED = "failed"
Payment = Literal["succeeded", "failed"]
CHARGE_OUTCOMES = ("completed", "pending", "declined")
CHARGE_COMPLETED, CHARGE_PENDING, CHARGE_DECLINED = CHARGE_OUTCOMES


class WebhookRefused(AppError):
    status_code = 400
    code = "bad_request"

    def __init__(self) -> None:
        super().__init__("the webhook signature is not valid")


class BillingUnavailable(Unavailable):
    def __init__(self) -> None:
        super().__init__("the payment service did not answer; try again")


class PriceNotReady(BillingUnavailable):
    pass


@dataclass(frozen=True)
class ChartPrice:
    tier: str
    rate_cents: int
    standard: bool


@dataclass(frozen=True)
class ChartRead:
    identifier: str
    customer_id: str
    price: ChartPrice
    read_at: datetime


@dataclass(frozen=True)
class CheckoutRequest:
    practice_id: str | None
    prices: tuple[ChartPrice, ...]
    email: str
    customer_id: str | None
    success_url: str
    cancel_url: str
    organization_id: str | None = None
    tier: str | None = None


@dataclass(frozen=True)
class SubscriptionRef:
    subscription_id: str
    customer_id: str | None


@dataclass(frozen=True)
class ProcessorEvent:
    event_id: str
    kind: str
    subscription_id: str | None
    payment: Payment | None
    charge_id: str | None = None


@dataclass(frozen=True)
class ProcessorSubscription:
    subscription_id: str
    customer_id: str | None
    practice_id: str | None
    status: str
    current_period_end: datetime | None
    cancel_at_period_end: bool
    chart_tiers: tuple[str, ...]
    organization_id: str | None = None
    tier: str | None = None


@dataclass(frozen=True)
class VaultedPayment:
    payment_token: str
    customer_id: str | None


@dataclass(frozen=True)
class ChargeRequest:
    payment_token: str
    amount_cents: int
    reference: str
    request_id: str
    description: str


@dataclass(frozen=True)
class ChargeResult:
    outcome: str
    order_id: str | None
    detail: str | None


class BillingProvider(Protocol):
    name: str
    keeps_state: bool

    async def checkout_url(self, request: CheckoutRequest) -> str: ...

    async def manage_url(self, ref: SubscriptionRef, *, return_url: str) -> str: ...

    async def cancel_at_period_end(self, ref: SubscriptionRef) -> None: ...

    async def cancel_now(self, ref: SubscriptionRef) -> None: ...

    async def cover_price(self, subscription_id: str, price: ChartPrice) -> None: ...

    async def report_read(self, read: ChartRead) -> None: ...

    async def read_event(self, body: bytes, headers: Mapping[str, str]) -> ProcessorEvent: ...

    async def subscription(self, subscription_id: str) -> ProcessorSubscription: ...


@runtime_checkable
class VaultBilling(BillingProvider, Protocol):
    async def vault_payment(self, setup_token: str) -> VaultedPayment: ...

    async def charge(self, request: ChargeRequest) -> ChargeResult: ...

    async def forget(self, payment_token: str) -> None: ...
