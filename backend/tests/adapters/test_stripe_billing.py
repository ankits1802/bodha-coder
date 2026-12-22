import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from typing import Any

import pytest

from app.adapters.billing_contract import (
    BillingUnavailable,
    ChartPrice,
    ChartRead,
    CheckoutRequest,
    PriceNotReady,
    SubscriptionRef,
    WebhookRefused,
)
from app.adapters.stripe_billing import (
    STRIPE_STATUSES,
    StripeBilling,
    chart_key,
    event_subscription_id,
    meter_event,
    subscription_state,
)
from app.models import SUBSCRIPTION_STATUSES

SECRET = "whsec_test_only"
PERIOD_END = 1_798_761_600
INVOICE_EVENT = b'{"id": "evt_1", "type": "invoice.paid", "data": {"object": {}}}'
QUERIES = ChartPrice("queries", 50, standard=True)
COMPLETE = ChartPrice("complete", 50, standard=True)
ARRANGED = ChartPrice("queries", 40, standard=False)
LISTED = {
    "bodha_chart_coding": ("price_coding", 20),
    "bodha_chart_queries": ("price_queries", 50),
    "bodha_chart_complete": ("price_complete", 50),
}


def chart_price_object(price_id: str, tier: str) -> dict[str, Any]:
    return {
        "id": price_id,
        "lookup_key": f"bodha_chart_{tier}",
        "metadata": {"app": "bodha-assure", "tier": tier},
        "recurring": {"meter": f"mtr_bodha_chart_{tier}"},
    }


def listed_price(lookup_key: str, price_id: str, cents: int) -> dict[str, Any]:
    return {
        "id": price_id,
        "product": f"prod_{lookup_key}",
        "unit_amount": cents,
        "recurring": {"meter": f"mtr_{lookup_key}"},
    }


class RecordingStripe:
    def __init__(self, subscription: dict[str, Any] | None = None, meters: dict[str, str] | None = None) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.subscription = subscription or {}
        self.prices = dict(LISTED)
        self.meters = dict(meters or {})
        self.down = False

    async def create_checkout_session(self, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("checkout", params))
        return {"url": "https://checkout.stripe.com/c/pay/cs_test_1"}

    async def create_portal_session(self, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("portal", params))
        return {"url": "https://billing.stripe.com/p/session/test_1"}

    async def retrieve_subscription(self, subscription_id: str) -> dict[str, Any]:
        self.calls.append(("retrieve", subscription_id))
        return self.subscription

    async def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("update", (subscription_id, params)))
        return self.subscription

    async def cancel_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("cancel now", (subscription_id, params)))
        return self.subscription

    async def find_price(self, lookup_key: str) -> dict[str, Any] | None:
        self.calls.append(("find price", lookup_key))
        found = self.prices.get(lookup_key)
        return listed_price(lookup_key, *found) if found else None

    async def create_price(self, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create price", params))
        key = params["lookup_key"]
        self.prices[key] = (f"price_{key}", params["unit_amount"])
        return {"id": f"price_{key}", "unit_amount": params["unit_amount"], "recurring": params["recurring"]}

    async def find_meter(self, event_name: str) -> dict[str, Any] | None:
        self.calls.append(("find meter", event_name))
        found = self.meters.get(event_name)
        return {"id": found, "event_name": event_name} if found else None

    async def create_meter(self, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create meter", params))
        self.meters[params["event_name"]] = f"mtr_{params['event_name']}"
        return {"id": self.meters[params["event_name"]]}

    async def create_subscription_item(self, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("add item", params))
        return {"id": "si_new"}

    async def create_meter_event(self, params: dict[str, Any]) -> dict[str, Any]:
        if self.down:
            raise BillingUnavailable()
        self.calls.append(("meter event", params))
        return {}


def request(customer_id: str | None = None, prices: tuple[ChartPrice, ...] = (QUERIES,)) -> CheckoutRequest:
    return CheckoutRequest(
        practice_id="practice-1",
        prices=prices,
        email="admin@lakeside.example.com",
        customer_id=customer_id,
        success_url="https://app.test/plan?checkout=done",
        cancel_url="https://app.test/plan?checkout=cancelled",
        tier=QUERIES.tier,
    )


def signed(body: bytes, *, secret: str = SECRET, at: int | None = None) -> dict[str, str]:
    stamp = int(time.time()) if at is None else at
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return {"stripe-signature": f"t={stamp},v1={digest}"}


def stripe_subscription(status: str = "active", **changes: Any) -> dict[str, Any]:
    item = {"id": "si_1", "price": chart_price_object("price_queries", "queries"), "current_period_end": PERIOD_END}
    return {
        "id": "sub_1",
        "status": status,
        "customer": "cus_1",
        "metadata": {"practice_id": "practice-1", "tier": "queries"},
        "cancel_at_period_end": False,
        "cancel_at": None,
        "items": {"data": [item]},
        **changes,
    }


async def test_checkout_asks_for_a_subscription_to_the_metered_price_of_the_tier_found_by_its_lookup_key():
    api = RecordingStripe()
    url = await StripeBilling(api, webhook_secret=SECRET).checkout_url(request())
    metadata = {"practice_id": "practice-1", "tier": "queries"}
    assert url == "https://checkout.stripe.com/c/pay/cs_test_1"
    assert api.calls == [
        ("find price", "bodha_chart_queries"),
        (
            "checkout",
            {
                "mode": "subscription",
                "line_items": [{"price": "price_queries"}],
                "client_reference_id": "practice-1",
                "metadata": metadata,
                "subscription_data": {"metadata": metadata},
                "allow_promotion_codes": True,
                "success_url": "https://app.test/plan?checkout=done",
                "cancel_url": "https://app.test/plan?checkout=cancelled",
                "customer_email": "admin@lakeside.example.com",
            },
        ),
    ]


async def test_a_returning_customer_is_named_instead_of_an_email_and_prices_are_looked_up_once():
    api = RecordingStripe()
    billing = StripeBilling(api, webhook_secret=SECRET)
    await billing.checkout_url(request(customer_id="cus_9", prices=(QUERIES, COMPLETE)))
    await billing.checkout_url(request(customer_id="cus_9", prices=(QUERIES,)))
    lookups = [call for call in api.calls if call[0] == "find price"]
    assert lookups == [("find price", "bodha_chart_queries"), ("find price", "bodha_chart_complete")]
    first = next(params for kind, params in api.calls if kind == "checkout")
    assert first["customer"] == "cus_9"
    assert "customer_email" not in first
    assert first["line_items"] == [{"price": "price_queries"}, {"price": "price_complete"}]


async def test_a_rate_arranged_by_hq_gets_its_own_meter_and_price_under_the_tier_product_once():
    api = RecordingStripe()
    billing = StripeBilling(api, webhook_secret=SECRET)
    await billing.checkout_url(request(prices=(ARRANGED,)))
    await billing.checkout_url(request(prices=(ARRANGED,)))
    created = [params for kind, params in api.calls if kind in ("create meter", "create price")]
    assert created == [
        {
            "display_name": "Bodha Assure charts read (queries, 40 cents)",
            "event_name": "bodha_chart_queries_40c",
            "default_aggregation": {"formula": "sum"},
            "customer_mapping": {"type": "by_id", "event_payload_key": "stripe_customer_id"},
            "value_settings": {"event_payload_key": "value"},
        },
        {
            "product": "prod_bodha_chart_queries",
            "currency": "usd",
            "unit_amount": 40,
            "billing_scheme": "per_unit",
            "recurring": {"interval": "month", "usage_type": "metered", "meter": "mtr_bodha_chart_queries_40c"},
            "lookup_key": "bodha_chart_queries_40c",
            "nickname": "queries at 40 cents per chart",
            "metadata": {"app": "bodha-assure", "tier": "queries"},
        },
    ]
    checkout = [params for kind, params in api.calls if kind == "checkout"][-1]
    assert checkout["line_items"] == [{"price": "price_bodha_chart_queries_40c"}]


async def test_a_listed_price_that_is_missing_makes_the_service_unavailable():
    api = RecordingStripe()
    api.prices.pop("bodha_chart_complete")
    with pytest.raises(BillingUnavailable) as refused:
        await StripeBilling(api, webhook_secret=SECRET).checkout_url(request(prices=(COMPLETE,)))
    assert not isinstance(refused.value, PriceNotReady)


async def test_a_listed_price_that_bills_another_rate_is_never_used_until_it_bills_the_chart_s_rate():
    api = RecordingStripe(stripe_subscription())
    api.prices["bodha_chart_complete"] = ("price_complete_75", 75)
    billing = StripeBilling(api, webhook_secret=SECRET)
    with pytest.raises(PriceNotReady):
        await billing.checkout_url(request(prices=(COMPLETE,)))
    with pytest.raises(PriceNotReady):
        await billing.cover_price("sub_1", COMPLETE)
    api.prices["bodha_chart_complete"] = ("price_complete", 50)
    await billing.cover_price("sub_1", COMPLETE)
    assert [call for call in api.calls if call[0] in ("checkout", "add item")] == [
        ("add item", {"subscription": "sub_1", "price": "price_complete"})
    ]


async def test_a_meter_the_subscription_already_bills_at_another_price_never_gets_a_second_item():
    old_item = {"id": "si_9", "price": {**chart_price_object("price_complete_75", "complete"), "unit_amount": 75}}
    api = RecordingStripe(stripe_subscription(items={"data": [old_item]}))
    with pytest.raises(PriceNotReady):
        await StripeBilling(api, webhook_secret=SECRET).cover_price("sub_1", COMPLETE)
    assert [call for call in api.calls if call[0] == "add item"] == []


def test_the_lookup_key_and_meter_name_are_the_tier_and_carry_a_rate_only_when_arranged():
    assert (chart_key(QUERIES), chart_key(ARRANGED)) == ("bodha_chart_queries", "bodha_chart_queries_40c")


async def test_a_signed_event_is_read_and_names_its_subscription():
    body = json.dumps(
        {"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {"subscription": "sub_1"}}}
    )
    event = await StripeBilling(RecordingStripe(), webhook_secret=SECRET).read_event(
        body.encode(), signed(body.encode())
    )
    assert (event.event_id, event.kind, event.subscription_id, event.payment) == (
        "evt_1",
        "checkout.session.completed",
        "sub_1",
        None,
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        signed(INVOICE_EVENT, secret="whsec_someone_else"),
        signed(INVOICE_EVENT, at=int(time.time()) - 600),
        {"stripe-signature": "not a signature"},
    ],
)
async def test_an_event_without_a_good_recent_signature_is_refused(headers):
    with pytest.raises(WebhookRefused):
        await StripeBilling(RecordingStripe(), webhook_secret=SECRET).read_event(INVOICE_EVENT, headers)


async def test_a_changed_body_breaks_the_signature():
    changed = INVOICE_EVENT.replace(b"evt_1", b"evt_2")
    with pytest.raises(WebhookRefused):
        await StripeBilling(RecordingStripe(), webhook_secret=SECRET).read_event(changed, signed(INVOICE_EVENT))


def test_an_invoice_names_its_subscription_through_its_parent():
    invoice = {"parent": {"subscription_details": {"subscription": "sub_7"}}}
    assert event_subscription_id("invoice.payment_failed", invoice) == "sub_7"
    assert event_subscription_id("customer.subscription.deleted", {"id": "sub_8"}) == "sub_8"
    assert event_subscription_id("charge.refunded", {"id": "ch_1"}) is None


def test_a_subscription_reads_its_period_end_its_tiers_and_the_tier_chosen_at_checkout():
    state = subscription_state(stripe_subscription())
    assert state.current_period_end == datetime(2027, 1, 1, tzinfo=UTC)
    assert (state.chart_tiers, state.tier, state.customer_id, state.practice_id) == (
        ("queries",),
        "queries",
        "cus_1",
        "practice-1",
    )
    assert (state.status, state.cancel_at_period_end) == ("active", False)


def test_only_prices_per_chart_count_as_tiers_and_each_tier_once():
    items = [
        {"id": "si_1", "price": chart_price_object("price_queries", "queries")},
        {"id": "si_2", "price": {"id": "price_ess_m", "lookup_key": "bodha_essentials_monthly", "metadata": {}}},
        {"id": "si_3", "price": chart_price_object("price_coding", "coding")},
        {
            "id": "si_4",
            "price": {**chart_price_object("price_q40", "queries"), "lookup_key": "bodha_chart_queries_40c"},
        },
    ]
    state = subscription_state(stripe_subscription(items={"data": items}, metadata={}))
    assert (state.chart_tiers, state.tier, state.current_period_end) == (("queries", "coding"), None, None)


def test_a_price_per_chart_without_its_lookup_key_still_names_its_tier_by_its_metadata():
    moved = {**chart_price_object("price_complete_75", "complete"), "lookup_key": None, "unit_amount": 75}
    by_hand = {"id": "price_by_hand", "lookup_key": None, "metadata": {"tier": "coding"}, "recurring": {"meter": "m"}}
    flat = {"id": "price_flat", "lookup_key": None, "metadata": {"tier": "queries"}, "recurring": {"interval": "month"}}
    items = [{"id": f"si_{index}", "price": price} for index, price in enumerate((moved, by_hand, flat))]
    state = subscription_state(stripe_subscription(items={"data": items}))
    assert state.chart_tiers == ("complete", "coding")


@pytest.mark.parametrize(
    ("stripe_status", "ours"),
    [("trialing", "active"), ("unpaid", "past_due"), ("incomplete", "pending"), ("incomplete_expired", "expired")],
)
def test_stripe_statuses_map_to_ours(stripe_status, ours):
    assert subscription_state(stripe_subscription(stripe_status)).status == ours


def test_every_stripe_status_maps_into_the_stored_vocabulary():
    assert set(STRIPE_STATUSES.values()) <= set(SUBSCRIPTION_STATUSES)


def test_a_scheduled_cancellation_counts_as_ending_at_period_end():
    assert subscription_state(stripe_subscription(cancel_at=PERIOD_END)).cancel_at_period_end


async def test_a_price_already_on_the_subscription_is_left_and_a_new_one_is_added_as_an_item():
    api = RecordingStripe(stripe_subscription())
    billing = StripeBilling(api, webhook_secret=SECRET)
    await billing.cover_price("sub_1", QUERIES)
    assert [call for call in api.calls if call[0] == "add item"] == []
    await billing.cover_price("sub_1", COMPLETE)
    assert api.calls[-1] == ("add item", {"subscription": "sub_1", "price": "price_complete"})


async def test_a_chart_read_is_sent_as_one_meter_event_on_the_meter_of_its_price():
    api = RecordingStripe()
    read_at = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    read = ChartRead("chart-note-1", "cus_1", ARRANGED, read_at)
    await StripeBilling(api, webhook_secret=SECRET).report_read(read)
    expected = {
        "event_name": "bodha_chart_queries_40c",
        "identifier": "chart-note-1",
        "timestamp": 1_796_050_800,
        "payload": {"stripe_customer_id": "cus_1", "value": "1"},
    }
    assert api.calls == [("meter event", expected)]
    assert meter_event(read) == expected


async def test_cancelling_keeps_access_to_the_end_of_the_period():
    api = RecordingStripe()
    await StripeBilling(api, webhook_secret=SECRET).cancel_at_period_end(SubscriptionRef("sub_1", "cus_1"))
    assert api.calls == [("update", ("sub_1", {"cancel_at_period_end": True}))]


async def test_the_billing_portal_opens_with_bodha_s_own_configuration_when_one_is_set() -> None:
    api = RecordingStripe()
    ref = SubscriptionRef("sub_9", "cus_9")

    await StripeBilling(api, webhook_secret=SECRET, portal_configuration="bpc_bodha").manage_url(
        ref, return_url="https://x/plan"
    )
    await StripeBilling(api, webhook_secret=SECRET).manage_url(ref, return_url="https://x/plan")

    assert api.calls == [
        ("portal", {"customer": "cus_9", "return_url": "https://x/plan", "configuration": "bpc_bodha"}),
        ("portal", {"customer": "cus_9", "return_url": "https://x/plan"}),
    ]


async def test_a_subscription_canceled_at_once_makes_no_invoice():
    api = RecordingStripe()
    await StripeBilling(api, webhook_secret=SECRET).cancel_now(SubscriptionRef("sub_2", "cus_1"))
    assert api.calls == [("cancel now", ("sub_2", {"invoice_now": False, "prorate": False}))]
