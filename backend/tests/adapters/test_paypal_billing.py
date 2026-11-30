import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from app.adapters.billing_contract import (
    CHARGE_COMPLETED,
    CHARGE_DECLINED,
    CHARGE_PENDING,
    PAYMENT_FAILED,
    PAYMENT_SUCCEEDED,
    BillingUnavailable,
    ChargeRequest,
    ChartPrice,
    ChartRead,
    CheckoutRequest,
    VaultBilling,
    WebhookRefused,
)
from app.adapters.paypal_billing import API_HOSTS, PayPalBilling, PayPalConfig, charge_result, dollars

CONFIG = PayPalConfig("client-1", "secret-1", "WH-1", "sandbox")
SIGNATURE = {
    "paypal-auth-algo": "SHA256withRSA",
    "paypal-cert-url": "https://api.sandbox.paypal.com/v1/notifications/certs/CERT-1",
    "paypal-transmission-id": "tx-1",
    "paypal-transmission-sig": "sig-1",
    "paypal-transmission-time": "2026-11-30T10:00:00Z",
}
APPROVE = "https://www.sandbox.paypal.com/agreements/approve?approval_session_id=AS-1"
SUCCESS = "https://app.test/settings/plan?checkout=paypal&state=signed"
CANCEL = "https://app.test/settings/plan?checkout=cancelled"


class PayPalSandbox:
    def __init__(self, answer: Callable[[httpx.Request], httpx.Response]) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json={"access_token": "token-1", "expires_in": 3600})
        return self.answer(request)

    def api_calls(self) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path != "/v1/oauth2/token"]


def billing(sandbox: PayPalSandbox) -> PayPalBilling:
    client = httpx.AsyncClient(base_url=API_HOSTS["sandbox"], transport=httpx.MockTransport(sandbox))
    return PayPalBilling(CONFIG, client)


def checkout_request() -> CheckoutRequest:
    return CheckoutRequest(
        practice_id="practice-1",
        prices=(ChartPrice("complete", 75, standard=True),),
        email="admin@lakeside.example.com",
        customer_id=None,
        success_url=SUCCESS,
        cancel_url=CANCEL,
        tier="complete",
    )


def charge_request(amount_cents: int = 95) -> ChargeRequest:
    description = "Bodha Assure charts read through 2026-11"
    return ChargeRequest("token-9", amount_cents, "charge-1", "bodha-charge-1-1", description)


def event_body(kind: str, resource: dict) -> bytes:
    return json.dumps({"id": "WH-EVT-1", "event_type": kind, "resource": resource}).encode()


def test_paypal_is_a_vault_billing_service_that_keeps_no_state_of_its_own():
    sandbox = PayPalSandbox(lambda request: httpx.Response(200, json={}))
    found = billing(sandbox)
    assert isinstance(found, VaultBilling)
    assert found.keeps_state is False


async def test_checkout_asks_paypal_to_save_the_account_for_unscheduled_charges_and_returns_its_approval_link():
    answer = {"id": "SETUP-1", "status": "PAYER_ACTION_REQUIRED", "links": [{"rel": "approve", "href": APPROVE}]}
    sandbox = PayPalSandbox(lambda request: httpx.Response(201, json=answer))

    url = await billing(sandbox).checkout_url(checkout_request())

    [created] = sandbox.api_calls()
    assert url == APPROVE
    assert (created.method, created.url.path, created.headers["authorization"]) == (
        "POST",
        "/v3/vault/setup-tokens",
        "Bearer token-1",
    )
    assert json.loads(created.content) == {
        "payment_source": {
            "paypal": {
                "description": "Bodha Assure charts read each month, charged in arrears",
                "usage_pattern": "UNSCHEDULED_POSTPAID",
                "usage_type": "MERCHANT",
                "permit_multiple_payment_tokens": False,
                "experience_context": {
                    "brand_name": "Bodha Assure",
                    "locale": "en-US",
                    "shipping_preference": "NO_SHIPPING",
                    "return_url": SUCCESS,
                    "cancel_url": CANCEL,
                },
            }
        }
    }


async def test_an_approved_setup_token_becomes_a_saved_payment_token():
    answer = {"id": "PT-1", "customer": {"id": "CUST-1"}}
    sandbox = PayPalSandbox(lambda request: httpx.Response(200, json=answer))

    vaulted = await billing(sandbox).vault_payment("SETUP-1")

    [exchanged] = sandbox.api_calls()
    assert (exchanged.url.path, json.loads(exchanged.content)) == (
        "/v3/vault/payment-tokens",
        {"payment_source": {"token": {"id": "SETUP-1", "type": "SETUP_TOKEN"}}},
    )
    assert (vaulted.payment_token, vaulted.customer_id) == ("PT-1", "CUST-1")


async def test_a_charge_captures_the_amount_in_dollars_against_the_saved_account_once_per_request_id():
    order = {
        "id": "ORDER-1",
        "status": "COMPLETED",
        "purchase_units": [{"payments": {"captures": [{"id": "CAP-1", "status": "COMPLETED"}]}}],
    }
    sandbox = PayPalSandbox(lambda request: httpx.Response(201, json=order))

    result = await billing(sandbox).charge(charge_request())

    [sent] = sandbox.api_calls()
    assert (sent.url.path, sent.headers["paypal-request-id"]) == ("/v2/checkout/orders", "bodha-charge-1-1")
    assert json.loads(sent.content) == {
        "intent": "CAPTURE",
        "purchase_units": [
            {
                "reference_id": "charge-1",
                "custom_id": "charge-1",
                "invoice_id": "bodha-charge-1",
                "description": "Bodha Assure charts read through 2026-11",
                "amount": {"currency_code": "USD", "value": "0.95"},
            }
        ],
        "payment_source": {"paypal": {"vault_id": "token-9"}},
    }
    assert (result.outcome, result.order_id, result.detail) == (CHARGE_COMPLETED, "ORDER-1", None)


def test_cents_are_written_as_dollars_with_two_places():
    assert [dollars(cents) for cents in (20, 95, 1500, 123456)] == ["0.20", "0.95", "15.00", "1234.56"]


def test_a_pending_or_declined_capture_is_read_from_the_order():
    pending = {"id": "O-2", "purchase_units": [{"payments": {"captures": [{"status": "PENDING"}]}}]}
    declined = {"id": "O-3", "purchase_units": [{"payments": {"captures": [{"status": "DECLINED"}]}}]}
    assert (charge_result(pending).outcome, charge_result(pending).detail) == (CHARGE_PENDING, "PENDING")
    assert (charge_result(declined).outcome, charge_result(declined).detail) == (CHARGE_DECLINED, "DECLINED")


async def test_a_refused_payment_is_a_decline_with_the_issue_and_a_server_error_is_no_answer():
    refusal = {"name": "UNPROCESSABLE_ENTITY", "details": [{"issue": "INSTRUMENT_DECLINED"}]}
    declined = await billing(PayPalSandbox(lambda request: httpx.Response(422, json=refusal))).charge(charge_request())
    assert (declined.outcome, declined.order_id, declined.detail) == (CHARGE_DECLINED, None, "INSTRUMENT_DECLINED")
    with pytest.raises(BillingUnavailable):
        await billing(PayPalSandbox(lambda request: httpx.Response(503))).charge(charge_request())


async def test_forgetting_deletes_the_saved_payment_token():
    sandbox = PayPalSandbox(lambda request: httpx.Response(204))
    await billing(sandbox).forget("PT-1")
    [deleted] = sandbox.api_calls()
    assert (deleted.method, deleted.url.path) == ("DELETE", "/v3/vault/payment-tokens/PT-1")


async def test_charts_are_never_reported_one_by_one_and_no_subscription_is_read_from_paypal():
    found = billing(PayPalSandbox(lambda request: httpx.Response(200, json={})))
    read = ChartRead("chart-1", "CUST-1", ChartPrice("complete", 75, standard=True), datetime(2026, 11, 30, tzinfo=UTC))
    with pytest.raises(ValueError):
        await found.report_read(read)
    with pytest.raises(ValueError):
        await found.subscription("PT-1")


async def test_a_webhook_is_read_only_after_paypal_verifies_its_signature():
    verdicts = iter(["SUCCESS", "FAILURE"])

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"verification_status": next(verdicts)})

    found = billing(PayPalSandbox(answer))
    deleted = await found.read_event(event_body("VAULT.PAYMENT-TOKEN.DELETED", {"id": "PT-1"}), SIGNATURE)
    assert (deleted.event_id, deleted.kind, deleted.subscription_id, deleted.payment) == (
        "WH-EVT-1",
        "VAULT.PAYMENT-TOKEN.DELETED",
        "PT-1",
        None,
    )
    with pytest.raises(WebhookRefused):
        await found.read_event(event_body("VAULT.PAYMENT-TOKEN.DELETED", {"id": "PT-1"}), SIGNATURE)
    with pytest.raises(WebhookRefused):
        await found.read_event(event_body("VAULT.PAYMENT-TOKEN.DELETED", {"id": "PT-1"}), {})


async def test_a_capture_event_names_the_charge_it_settles():
    found = billing(PayPalSandbox(lambda request: httpx.Response(200, json={"verification_status": "SUCCESS"})))
    completed = await found.read_event(event_body("PAYMENT.CAPTURE.COMPLETED", {"custom_id": "charge-1"}), SIGNATURE)
    denied = await found.read_event(event_body("PAYMENT.CAPTURE.DENIED", {"custom_id": "charge-2"}), SIGNATURE)
    assert (completed.charge_id, completed.payment) == ("charge-1", PAYMENT_SUCCEEDED)
    assert (denied.charge_id, denied.payment) == ("charge-2", PAYMENT_FAILED)
