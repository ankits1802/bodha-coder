from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Mapping
from datetime import UTC, datetime
from typing import Any, Protocol

import stripe

from app.adapters.billing_contract import (
    PAYMENT_FAILED,
    PAYMENT_SUCCEEDED,
    BillingUnavailable,
    ChartPrice,
    ChartRead,
    CheckoutRequest,
    PriceNotReady,
    ProcessorEvent,
    ProcessorSubscription,
    SubscriptionRef,
    WebhookRefused,
)

__all__ = [
    "HANDLED_EVENTS",
    "ORGANIZATION_KEY",
    "PRACTICE_KEY",
    "STRIPE",
    "STRIPE_STATUSES",
    "TIER_KEY",
    "StripeApi",
    "StripeBilling",
    "StripeSdk",
    "chart_key",
    "checkout_params",
    "event_subscription_id",
    "meter_event",
    "object_id",
    "price_meter",
    "price_params",
    "subscription_state",
]

logger = logging.getLogger("bodha.billing")
STRIPE = "stripe"
SIGNATURE_HEADER = "stripe-signature"
SIGNATURE_TOLERANCE_SECONDS = 300
NETWORK_RETRIES = 2
CHART_KEY_PREFIX = "bodha_chart_"
TIER_KEY = "tier"
APP_KEY = "app"
APP_NAME = "bodha-assure"
CUSTOMER_PAYLOAD_KEY = "stripe_customer_id"
VALUE_PAYLOAD_KEY = "value"
CHARTS_PER_READ = "1"
CANCEL_WITHOUT_INVOICE = {"invoice_now": False, "prorate": False}
CURRENCY = "usd"
CHECKOUT_COMPLETED = "checkout.session.completed"
PRACTICE_KEY = "practice_id"
ORGANIZATION_KEY = "organization_id"
SUBSCRIPTION_EVENTS = (
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
)
INVOICE_PAYMENTS = {"invoice.paid": PAYMENT_SUCCEEDED, "invoice.payment_failed": PAYMENT_FAILED}
UNPAID_INVOICE = "open"
HANDLED_EVENTS = (CHECKOUT_COMPLETED, *SUBSCRIPTION_EVENTS, *INVOICE_PAYMENTS)
STRIPE_STATUSES = {
    "active": "active",
    "trialing": "active",
    "past_due": "past_due",
    "unpaid": "past_due",
    "paused": "past_due",
    "canceled": "canceled",
    "incomplete": "pending",
    "incomplete_expired": "expired",
}


class StripeApi(Protocol):
    async def create_checkout_session(self, params: dict[str, Any]) -> dict[str, Any]: ...

    async def create_portal_session(self, params: dict[str, Any]) -> dict[str, Any]: ...

    async def retrieve_subscription(self, subscription_id: str) -> dict[str, Any]: ...

    async def retrieve_invoice(self, invoice_id: str) -> dict[str, Any]: ...

    async def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]: ...

    async def cancel_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]: ...

    async def find_price(self, lookup_key: str) -> dict[str, Any] | None: ...

    async def create_price(self, params: dict[str, Any]) -> dict[str, Any]: ...

    async def find_meter(self, event_name: str) -> dict[str, Any] | None: ...

    async def create_meter(self, params: dict[str, Any]) -> dict[str, Any]: ...

    async def create_subscription_item(self, params: dict[str, Any]) -> dict[str, Any]: ...

    async def create_meter_event(self, params: dict[str, Any]) -> dict[str, Any]: ...


class StripeSdk:
    def __init__(self, secret_key: str) -> None:
        self._client = stripe.StripeClient(
            secret_key, http_client=stripe.HTTPXClient(), max_network_retries=NETWORK_RETRIES
        )

    async def create_checkout_session(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.checkout.sessions.create_async(params))

    async def create_portal_session(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.billing_portal.sessions.create_async(params))

    async def retrieve_subscription(self, subscription_id: str) -> dict[str, Any]:
        return await _plain(self._client.v1.subscriptions.retrieve_async(subscription_id))

    async def retrieve_invoice(self, invoice_id: str) -> dict[str, Any]:
        return await _plain(self._client.v1.invoices.retrieve_async(invoice_id))

    async def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.subscriptions.update_async(subscription_id, params))

    async def cancel_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.subscriptions.cancel_async(subscription_id, params))

    async def find_price(self, lookup_key: str) -> dict[str, Any] | None:
        found = await _plain(self._client.v1.prices.list_async({"lookup_keys": [lookup_key], "active": True}))
        return next(iter(found.get("data") or []), None)

    async def create_price(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.prices.create_async(params))

    async def find_meter(self, event_name: str) -> dict[str, Any] | None:
        found = await _plain(self._client.v1.billing.meters.list_async({"status": "active", "limit": 100}))
        return next((meter for meter in found.get("data") or [] if meter.get("event_name") == event_name), None)

    async def create_meter(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.billing.meters.create_async(params))

    async def create_subscription_item(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.subscription_items.create_async(params))

    async def create_meter_event(self, params: dict[str, Any]) -> dict[str, Any]:
        return await _plain(self._client.v1.billing.meter_events.create_async(params))


class StripeBilling:
    name = STRIPE
    keeps_state = True

    def __init__(self, api: StripeApi, *, webhook_secret: str, portal_configuration: str | None = None) -> None:
        self._api = api
        self._webhook_secret = webhook_secret
        self._portal_configuration = portal_configuration
        self._prices: dict[ChartPrice, dict[str, Any]] = {}

    async def checkout_url(self, request: CheckoutRequest) -> str:
        price_ids = [str((await self._price(price))["id"]) for price in request.prices]
        session = await self._api.create_checkout_session(checkout_params(request, price_ids))
        return str(session["url"])

    async def manage_url(self, ref: SubscriptionRef, *, return_url: str) -> str:
        params = {"customer": ref.customer_id, "return_url": return_url}
        if self._portal_configuration:
            params["configuration"] = self._portal_configuration
        portal = await self._api.create_portal_session(params)
        return str(portal["url"])

    async def cancel_at_period_end(self, ref: SubscriptionRef) -> None:
        await self._api.update_subscription(ref.subscription_id, {"cancel_at_period_end": True})

    async def cancel_now(self, ref: SubscriptionRef) -> None:
        await self._api.cancel_subscription(ref.subscription_id, CANCEL_WITHOUT_INVOICE)

    async def cover_price(self, subscription_id: str, price: ChartPrice) -> None:
        listed = await self._price(price)
        items = _items(await self._api.retrieve_subscription(subscription_id))
        if listed["id"] in _price_ids(items):
            return
        if price_meter(listed) in _meters(items):
            logger.warning("a subscription already bills the meter of %s at another price", chart_key(price))
            raise PriceNotReady()
        await self._api.create_subscription_item({"subscription": subscription_id, "price": listed["id"]})

    async def report_read(self, read: ChartRead) -> None:
        await self._api.create_meter_event(meter_event(read))

    async def _price(self, price: ChartPrice) -> dict[str, Any]:
        if price not in self._prices:
            found = await self._api.find_price(chart_key(price)) or await self._custom_price(price)
            if found.get("unit_amount") != price.rate_cents:
                logger.warning("the Stripe price %s does not bill %s cents", chart_key(price), price.rate_cents)
                raise PriceNotReady()
            self._prices[price] = found
        return self._prices[price]

    async def _custom_price(self, price: ChartPrice) -> dict[str, Any]:
        standard = await self._api.find_price(chart_key(ChartPrice(price.tier, price.rate_cents, standard=True)))
        if price.standard or standard is None:
            raise BillingUnavailable()
        key = chart_key(price)
        meter = await self._api.find_meter(key) or await self._api.create_meter(_meter_params(price))
        return await self._api.create_price(price_params(price, object_id(standard.get("product")) or "", meter["id"]))

    async def read_event(self, body: bytes, headers: Mapping[str, str]) -> ProcessorEvent:
        try:
            stripe.WebhookSignature.verify_header(
                body, headers.get(SIGNATURE_HEADER), self._webhook_secret, tolerance=SIGNATURE_TOLERANCE_SECONDS
            )
            event = json.loads(body)
        except (stripe.SignatureVerificationError, ValueError) as error:
            raise WebhookRefused() from error
        kind = str(event["type"])
        found = event["data"]["object"]
        subscription_id = event_subscription_id(kind, found)
        payment = await self._payment(kind, object_id(found.get("id")), subscription_id)
        return ProcessorEvent(str(event["id"]), kind, subscription_id, payment)

    async def subscription(self, subscription_id: str) -> ProcessorSubscription:
        return subscription_state(await self._api.retrieve_subscription(subscription_id))

    async def _payment(self, kind: str, invoice_id: str | None, subscription_id: str | None) -> str | None:
        payment = INVOICE_PAYMENTS.get(kind)
        if payment != PAYMENT_FAILED or invoice_id is None or subscription_id is None:
            return payment
        if (await self._api.retrieve_invoice(invoice_id)).get("status") != UNPAID_INVOICE:
            return None
        latest = object_id((await self._api.retrieve_subscription(subscription_id)).get("latest_invoice"))
        return payment if latest == invoice_id else None


def chart_key(price: ChartPrice) -> str:
    base = f"{CHART_KEY_PREFIX}{price.tier}"
    return base if price.standard else f"{base}_{price.rate_cents}c"


def meter_event(read: ChartRead) -> dict[str, Any]:
    return {
        "event_name": chart_key(read.price),
        "identifier": read.identifier,
        "timestamp": int(read.read_at.timestamp()),
        "payload": {CUSTOMER_PAYLOAD_KEY: read.customer_id, VALUE_PAYLOAD_KEY: CHARTS_PER_READ},
    }


def checkout_params(request: CheckoutRequest, price_ids: list[str]) -> dict[str, Any]:
    metadata = {**_owner_metadata(request), **({TIER_KEY: request.tier} if request.tier else {})}
    customer = {"customer": request.customer_id} if request.customer_id else {"customer_email": request.email}
    return {
        "mode": "subscription",
        "line_items": [{"price": price_id} for price_id in dict.fromkeys(price_ids)],
        "client_reference_id": request.organization_id or request.practice_id,
        "metadata": metadata,
        "subscription_data": {"metadata": metadata},
        "allow_promotion_codes": True,
        "success_url": request.success_url,
        "cancel_url": request.cancel_url,
        **customer,
    }


def _owner_metadata(request: CheckoutRequest) -> dict[str, str]:
    if request.organization_id:
        return {ORGANIZATION_KEY: request.organization_id}
    return {PRACTICE_KEY: request.practice_id or ""}


def event_subscription_id(kind: str, found: Mapping[str, Any]) -> str | None:
    if kind == CHECKOUT_COMPLETED:
        return object_id(found.get("subscription"))
    if kind in SUBSCRIPTION_EVENTS:
        return object_id(found.get("id"))
    if kind in INVOICE_PAYMENTS:
        details = (found.get("parent") or {}).get("subscription_details") or {}
        return object_id(details.get("subscription") or found.get("subscription"))
    return None


def subscription_state(data: Mapping[str, Any]) -> ProcessorSubscription:
    status = str(data["status"])
    if status not in STRIPE_STATUSES:
        raise ValueError(f"unknown Stripe subscription status {status}")
    items = _items(data)
    period_end = next((item.get("current_period_end") for item in items if item.get("current_period_end")), None)
    period_end = period_end or data.get("current_period_end")
    metadata = data.get("metadata") or {}
    return ProcessorSubscription(
        subscription_id=str(data["id"]),
        customer_id=object_id(data.get("customer")),
        practice_id=metadata.get(PRACTICE_KEY) or None,
        organization_id=metadata.get(ORGANIZATION_KEY) or None,
        status=STRIPE_STATUSES[status],
        current_period_end=datetime.fromtimestamp(int(period_end), UTC) if period_end else None,
        cancel_at_period_end=bool(data.get("cancel_at_period_end") or data.get("cancel_at")),
        chart_tiers=_chart_tiers(items),
        tier=metadata.get(TIER_KEY) or None,
    )


def _items(data: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return list((data.get("items") or {}).get("data") or [])


def _price_ids(items: list[Mapping[str, Any]]) -> set[str]:
    return {found for item in items if (found := object_id(item.get("price")))}


def price_meter(price: Any) -> str | None:
    recurring = price.get("recurring") if isinstance(price, Mapping) else None
    return object_id((recurring or {}).get("meter"))


def _meters(items: list[Mapping[str, Any]]) -> set[str]:
    return {found for item in items if (found := price_meter(item.get("price")))}


def _chart_tiers(items: list[Mapping[str, Any]]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(tier for item in items if (tier := _chart_tier(item.get("price")))))


def _chart_tier(price: Any) -> str | None:
    if not isinstance(price, Mapping):
        return None
    metadata = price.get("metadata") or {}
    tier = metadata.get(TIER_KEY)
    keyed = str(price.get("lookup_key") or "").startswith(CHART_KEY_PREFIX)
    marked = metadata.get(APP_KEY) == APP_NAME or price_meter(price) is not None
    return str(tier) if tier and (keyed or marked) else None


def _meter_params(price: ChartPrice) -> dict[str, Any]:
    return {
        "display_name": f"Bodha Assure charts read ({price.tier}, {price.rate_cents} cents)",
        "event_name": chart_key(price),
        "default_aggregation": {"formula": "sum"},
        "customer_mapping": {"type": "by_id", "event_payload_key": CUSTOMER_PAYLOAD_KEY},
        "value_settings": {"event_payload_key": VALUE_PAYLOAD_KEY},
    }


def price_params(price: ChartPrice, product_id: str, meter_id: str) -> dict[str, Any]:
    return {
        "product": product_id,
        "currency": CURRENCY,
        "unit_amount": price.rate_cents,
        "billing_scheme": "per_unit",
        "recurring": {"interval": "month", "usage_type": "metered", "meter": meter_id},
        "lookup_key": chart_key(price),
        "nickname": f"{price.tier} at {price.rate_cents} cents per chart",
        "metadata": {APP_KEY: APP_NAME, TIER_KEY: price.tier},
    }


def object_id(value: Any) -> str | None:
    if isinstance(value, Mapping):
        value = value.get("id")
    return str(value) if value else None


async def _plain(call: Awaitable[stripe.StripeObject]) -> dict[str, Any]:
    try:
        found = await call
    except stripe.StripeError as error:
        logger.warning("Stripe request failed (%s)", type(error).__name__)
        raise BillingUnavailable() from error
    return found.to_dict()
