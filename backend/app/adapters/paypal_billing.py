from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import quote

import httpx

from app.adapters.billing_contract import (
    CHARGE_COMPLETED,
    CHARGE_DECLINED,
    CHARGE_PENDING,
    PAYMENT_FAILED,
    PAYMENT_SUCCEEDED,
    BillingUnavailable,
    ChargeRequest,
    ChargeResult,
    ChartPrice,
    ChartRead,
    CheckoutRequest,
    ProcessorEvent,
    ProcessorSubscription,
    SubscriptionRef,
    VaultedPayment,
    WebhookRefused,
)

__all__ = [
    "API_HOSTS",
    "CAPTURE_EVENTS",
    "PAYPAL",
    "TOKEN_DELETED",
    "PayPalBilling",
    "PayPalConfig",
    "charge_body",
    "charge_result",
    "dollars",
    "paypal_client",
    "read_paypal_event",
    "setup_body",
]

logger = logging.getLogger("bodha.billing")
PAYPAL = "paypal"
API_HOSTS = {"sandbox": "https://api-m.sandbox.paypal.com", "live": "https://api-m.paypal.com"}
AUTOPAY_PAGES = {
    "sandbox": "https://www.sandbox.paypal.com/myaccount/autopay/",
    "live": "https://www.paypal.com/myaccount/autopay/",
}
SIGNATURE_HEADERS = {
    "auth_algo": "paypal-auth-algo",
    "cert_url": "paypal-cert-url",
    "transmission_id": "paypal-transmission-id",
    "transmission_sig": "paypal-transmission-sig",
    "transmission_time": "paypal-transmission-time",
}
TOKEN_DELETED = "VAULT.PAYMENT-TOKEN.DELETED"
CAPTURE_EVENTS = {
    "PAYMENT.CAPTURE.COMPLETED": PAYMENT_SUCCEEDED,
    "PAYMENT.CAPTURE.DENIED": PAYMENT_FAILED,
    "PAYMENT.CAPTURE.DECLINED": PAYMENT_FAILED,
}
CAPTURE_STATUSES = {"COMPLETED": CHARGE_COMPLETED, "PENDING": CHARGE_PENDING}
DECLINED_STATUS = 422
BRAND_NAME = "Bodha Assure"
VAULT_DESCRIPTION = "Bodha Assure charts read each month, charged in arrears"
CURRENCY = "USD"
CENTS = Decimal(100)
VERIFIED = "SUCCESS"
TIMEOUT_SECONDS = 20
TOKEN_MARGIN_SECONDS = 60
DETAIL_LENGTH = 200
KEPT_BY_BODHA = "Bodha keeps PayPal billing state; it never asks PayPal for a subscription"
CHARGED_MONTHLY = "PayPal charts are charged once a month, never reported one by one"


@dataclass(frozen=True)
class PayPalConfig:
    client_id: str
    client_secret: str
    webhook_id: str
    environment: str


def paypal_client(environment: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=API_HOSTS[environment], timeout=TIMEOUT_SECONDS)


class PayPalBilling:
    name = PAYPAL
    keeps_state = False

    def __init__(self, config: PayPalConfig, client: httpx.AsyncClient) -> None:
        self._config = config
        self._client = client
        self._token: str | None = None
        self._token_until = 0.0

    async def checkout_url(self, request: CheckoutRequest) -> str:
        created = await self._send("POST", "/v3/vault/setup-tokens", setup_body(request))
        approval = _link(created, "approve")
        if approval is None:
            raise BillingUnavailable()
        return approval

    async def manage_url(self, ref: SubscriptionRef, *, return_url: str) -> str:
        return AUTOPAY_PAGES[self._config.environment]

    async def cancel_at_period_end(self, ref: SubscriptionRef) -> None:
        return None

    async def cancel_now(self, ref: SubscriptionRef) -> None:
        await self.forget(ref.subscription_id)

    async def cover_price(self, subscription_id: str, price: ChartPrice) -> None:
        return None

    async def report_read(self, read: ChartRead) -> None:
        raise ValueError(CHARGED_MONTHLY)

    async def subscription(self, subscription_id: str) -> ProcessorSubscription:
        raise ValueError(KEPT_BY_BODHA)

    async def vault_payment(self, setup_token: str) -> VaultedPayment:
        body = {"payment_source": {"token": {"id": setup_token, "type": "SETUP_TOKEN"}}}
        created = await self._send("POST", "/v3/vault/payment-tokens", body)
        found = created.get("id")
        if not found:
            raise BillingUnavailable()
        return VaultedPayment(str(found), (created.get("customer") or {}).get("id"))

    async def charge(self, request: ChargeRequest) -> ChargeResult:
        headers = {"PayPal-Request-Id": request.request_id}
        response = await self._raw("POST", "/v2/checkout/orders", charge_body(request), headers)
        if response.status_code == DECLINED_STATUS:
            return ChargeResult(CHARGE_DECLINED, None, _issue(response))
        _raise_for_status(response)
        return charge_result(response.json())

    async def forget(self, payment_token: str) -> None:
        await self._send("DELETE", f"/v3/vault/payment-tokens/{quote(payment_token, safe='')}")

    async def read_event(self, body: bytes, headers: Mapping[str, str]) -> ProcessorEvent:
        signature = {field: headers.get(header) for field, header in SIGNATURE_HEADERS.items()}
        try:
            event = json.loads(body)
        except ValueError as error:
            raise WebhookRefused() from error
        if not all(signature.values()) or not isinstance(event, dict) or not event.get("id"):
            raise WebhookRefused()
        check = {**signature, "webhook_id": self._config.webhook_id, "webhook_event": event}
        verdict = await self._send("POST", "/v1/notifications/verify-webhook-signature", check)
        if verdict.get("verification_status") != VERIFIED:
            raise WebhookRefused()
        return read_paypal_event(event)

    async def _send(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._raw(method, path, body, {})
        _raise_for_status(response)
        return response.json() if response.content else {}

    async def _raw(
        self, method: str, path: str, body: dict[str, Any] | None, headers: Mapping[str, str]
    ) -> httpx.Response:
        sent = {"Authorization": f"Bearer {await self._access_token()}", **headers}
        return await self._call(self._client.build_request(method, path, json=body, headers=sent))

    async def _access_token(self) -> str:
        if self._token is not None and time.monotonic() < self._token_until:
            return self._token
        credentials = (self._config.client_id, self._config.client_secret)
        request = self._client.build_request("POST", "/v1/oauth2/token", data={"grant_type": "client_credentials"})
        granted = await self._call(request, auth=credentials)
        _raise_for_status(granted)
        payload = granted.json()
        self._token = str(payload["access_token"])
        self._token_until = time.monotonic() + int(payload.get("expires_in", 0)) - TOKEN_MARGIN_SECONDS
        return self._token

    async def _call(self, request: httpx.Request, *, auth: tuple[str, str] | None = None) -> httpx.Response:
        try:
            return await self._client.send(request, auth=auth)
        except httpx.HTTPError as error:
            logger.warning("PayPal request failed (%s)", type(error).__name__)
            raise BillingUnavailable() from error


def setup_body(request: CheckoutRequest) -> dict[str, Any]:
    return {
        "payment_source": {
            "paypal": {
                "description": VAULT_DESCRIPTION,
                "usage_pattern": "UNSCHEDULED_POSTPAID",
                "usage_type": "MERCHANT",
                "permit_multiple_payment_tokens": False,
                "experience_context": {
                    "brand_name": BRAND_NAME,
                    "locale": "en-US",
                    "shipping_preference": "NO_SHIPPING",
                    "return_url": request.success_url,
                    "cancel_url": request.cancel_url,
                },
            }
        }
    }


def charge_body(request: ChargeRequest) -> dict[str, Any]:
    return {
        "intent": "CAPTURE",
        "purchase_units": [
            {
                "reference_id": request.reference,
                "custom_id": request.reference,
                "invoice_id": f"bodha-{request.reference}",
                "description": request.description,
                "amount": {"currency_code": CURRENCY, "value": dollars(request.amount_cents)},
            }
        ],
        "payment_source": {"paypal": {"vault_id": request.payment_token}},
    }


def dollars(cents: int) -> str:
    return f"{(Decimal(cents) / CENTS).quantize(Decimal('0.01'))}"


def charge_result(order: Mapping[str, Any]) -> ChargeResult:
    order_id = str(order["id"]) if order.get("id") else None
    captures = [
        capture
        for unit in order.get("purchase_units") or []
        for capture in ((unit.get("payments") or {}).get("captures") or [])
    ]
    status = str(captures[0].get("status", "")) if captures else str(order.get("status", ""))
    outcome = CAPTURE_STATUSES.get(status, CHARGE_DECLINED)
    return ChargeResult(outcome, order_id, None if outcome == CHARGE_COMPLETED else status[:DETAIL_LENGTH] or None)


def read_paypal_event(event: Mapping[str, Any]) -> ProcessorEvent:
    kind = str(event.get("event_type", ""))
    resource = event.get("resource") or {}
    if kind == TOKEN_DELETED:
        token = resource.get("id")
        return ProcessorEvent(str(event["id"]), kind, str(token) if token else None, None)
    if kind in CAPTURE_EVENTS:
        reference = resource.get("custom_id")
        return ProcessorEvent(str(event["id"]), kind, None, CAPTURE_EVENTS[kind], str(reference) if reference else None)
    return ProcessorEvent(str(event["id"]), kind, None, None)


def _raise_for_status(response: httpx.Response) -> None:
    if response.is_success:
        return
    logger.warning("PayPal answered %s", response.status_code)
    raise BillingUnavailable()


def _issue(response: httpx.Response) -> str:
    try:
        details = response.json().get("details") or []
    except ValueError:
        return "declined"
    issue = details[0].get("issue") if details and isinstance(details[0], dict) else None
    return str(issue or "declined")[:DETAIL_LENGTH]


def _link(found: Mapping[str, Any], relation: str) -> str | None:
    for link in found.get("links") or []:
        if link.get("rel") == relation and link.get("href"):
            return str(link["href"])
    return None
