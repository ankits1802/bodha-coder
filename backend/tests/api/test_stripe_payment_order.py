import hashlib
import hmac
import json
import time
from typing import Any

from sqlalchemy import select

from app.adapters.stripe_billing import StripeBilling
from app.core.db import SessionFactory
from app.models import Practice, Subscription
from tests.api.billing_helpers import LAST_PAID_DAY, PERIOD_END, practice_on_plan
from tests.api.inbox_helpers import inbox_of

SECRET = "whsec_test_only"
PAID, FAILED = "invoice.paid", "invoice.payment_failed"
CHART_PRICE = {
    "id": "price_complete",
    "lookup_key": "bodha_chart_complete",
    "metadata": {"app": "bodha-assure", "tier": "complete"},
    "recurring": {"meter": "mtr_bodha_chart_complete"},
}


class StripeAccount:
    def __init__(self, practice_id: str, *, status: str, latest_invoice: str, invoices: dict[str, str]) -> None:
        item = {"id": "si_1", "price": CHART_PRICE, "current_period_end": int(PERIOD_END.timestamp())}
        self.subscription = {
            "id": "sub_1",
            "object": "subscription",
            "status": status,
            "customer": "cus_1",
            "metadata": {"practice_id": practice_id},
            "cancel_at_period_end": False,
            "cancel_at": None,
            "items": {"object": "list", "data": [item]},
            "latest_invoice": latest_invoice,
        }
        self.invoices = invoices

    async def retrieve_subscription(self, subscription_id: str) -> dict[str, Any]:
        return self.subscription

    async def retrieve_invoice(self, invoice_id: str) -> dict[str, Any]:
        return {"id": invoice_id, "object": "invoice", "status": self.invoices[invoice_id]}


async def _deliver(harness, event_id: str, kind: str, invoice_id: str) -> None:
    invoice = {"id": invoice_id, "object": "invoice", "parent": {"subscription_details": {"subscription": "sub_1"}}}
    body = json.dumps({"id": event_id, "object": "event", "type": kind, "data": {"object": invoice}}).encode()
    stamp = int(time.time())
    digest = hmac.new(SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    headers = {"stripe-signature": f"t={stamp},v1={digest}"}
    response = await harness.client.post("/api/billing-webhooks/stripe", content=body, headers=headers)
    assert response.status_code == 204, response.text


async def _paying_practice(harness, **details: Any):
    practice = await practice_on_plan(harness, "trial")
    account = StripeAccount(practice.id, **details)
    harness.billing["stripe"] = StripeBilling(account, webhook_secret=SECRET)
    return practice, account


async def _standing(practice_id: str) -> tuple[str, bool, object]:
    async with SessionFactory() as db:
        row = await db.scalar(select(Subscription).where(Subscription.practice_id == practice_id))
        renews_on = (await db.get_one(Practice, practice_id)).renews_on
    assert row is not None
    return row.status, row.past_due_since is not None, renews_on


async def test_a_payment_failure_delivered_after_its_invoice_was_paid_leaves_the_practice_paid(harness):
    practice, _ = await _paying_practice(harness, status="active", latest_invoice="in_1", invoices={"in_1": "paid"})
    await _deliver(harness, "evt_paid", PAID, "in_1")

    await _deliver(harness, "evt_failed_earlier", FAILED, "in_1")

    assert await _standing(practice.id) == ("active", False, LAST_PAID_DAY)
    assert (await inbox_of(harness, practice.admin))["items"] == []


async def test_a_payment_failure_for_an_invoice_that_is_no_longer_the_latest_leaves_the_practice_paid(harness):
    invoices = {"in_1": "open", "in_2": "paid"}
    practice, _ = await _paying_practice(harness, status="active", latest_invoice="in_2", invoices=invoices)
    await _deliver(harness, "evt_paid", PAID, "in_2")

    await _deliver(harness, "evt_failed_earlier", FAILED, "in_1")

    assert await _standing(practice.id) == ("active", False, LAST_PAID_DAY)


async def test_a_payment_failure_for_the_latest_invoice_still_unpaid_puts_the_practice_past_due(harness):
    practice, account = await _paying_practice(
        harness, status="active", latest_invoice="in_1", invoices={"in_1": "paid"}
    )
    await _deliver(harness, "evt_paid", PAID, "in_1")
    account.subscription["latest_invoice"], account.invoices["in_2"] = "in_2", "open"

    await _deliver(harness, "evt_failed", FAILED, "in_2")

    status, past_due, _ = await _standing(practice.id)
    assert (status, past_due) == ("past_due", True)
    assert [item["kind"] for item in (await inbox_of(harness, practice.admin))["items"]] == ["payment_failed"]
