from app.adapters.billing_contract import ChartPrice, CheckoutRequest
from app.adapters.stripe_billing import checkout_params
from app.adapters.stripe_billing import subscription_state as stripe_state

ORGANIZATION_METADATA = {"organization_id": "org-1"}
PRICES = (ChartPrice("complete", 75, standard=True), ChartPrice("coding", 20, standard=True))


def organization_checkout() -> CheckoutRequest:
    return CheckoutRequest(
        practice_id=None,
        organization_id="org-1",
        prices=PRICES,
        email="owner@acme.example.com",
        customer_id=None,
        success_url="https://app.test/organizations/org-1/plan?checkout=done",
        cancel_url="https://app.test/organizations/org-1/plan?checkout=cancelled",
    )


def test_stripe_names_the_organization_in_the_checkout_and_reads_it_back():
    params = checkout_params(organization_checkout(), ["price_complete", "price_coding", "price_complete"])
    assert params["client_reference_id"] == "org-1"
    assert params["subscription_data"]["metadata"] == ORGANIZATION_METADATA
    assert params["line_items"] == [{"price": "price_complete"}, {"price": "price_coding"}]
    price = {"id": "price_complete", "lookup_key": "bodha_chart_complete", "metadata": {"tier": "complete"}}
    item = {"price": price, "current_period_end": 1_900_000_000}
    state = stripe_state(
        {
            "id": "sub_1",
            "status": "active",
            "customer": "cus_1",
            "metadata": {"organization_id": "org-1"},
            "items": {"data": [item]},
        }
    )
    assert (state.organization_id, state.practice_id, state.chart_tiers, state.tier) == (
        "org-1",
        None,
        ("complete",),
        None,
    )
