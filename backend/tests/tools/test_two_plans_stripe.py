from __future__ import annotations

import copy
from typing import Any

import pytest
from move_to_two_plans import main
from two_plans import (
    ADD,
    COMPLETE_KEY,
    FEEDBACK_KEY,
    HOLD,
    KEEP,
    REPLACE,
    MoveRefused,
    apply_plan,
    move_params,
    plan_lines,
    plan_moves,
)

from app.models.service_tiers import TIER_RATES_CENTS

COMPLETE_METER = "mtr_complete"


def price(price_id: str, product: str, cents: int, meter: str, lookup_key: str | None = None) -> dict[str, Any]:
    found = {"id": price_id, "product": product, "unit_amount": cents, "active": True, "recurring": {"meter": meter}}
    return {**found, "lookup_key": lookup_key}


def subscription(subscription_id: str, owner: dict[str, str], mode: str, *prices: dict[str, Any], **extra) -> dict:
    items = [{"id": f"si_{subscription_id}_{index}", "price": found} for index, found in enumerate(prices)]
    data = {"id": subscription_id, "status": "active", "metadata": owner, "billing_mode": {"type": mode}}
    return {**data, "items": {"data": items}, **extra}


OLD_COMPLETE = price("price_complete_75", "prod_complete", 75, COMPLETE_METER, COMPLETE_KEY)
ARRANGED = price("price_complete_30", "prod_complete", 30, "mtr_complete_30c", "bodha_chart_complete_30c")
FEEDBACK = price("price_queries", "prod_queries", 50, "mtr_queries", FEEDBACK_KEY)
CODING = price("price_coding", "prod_coding", 20, "mtr_coding", "bodha_chart_coding")


class FakeStripe:
    def __init__(self, subscriptions: list[dict[str, Any]]) -> None:
        self.prices = [copy.deepcopy(found) for found in (OLD_COMPLETE, ARRANGED, FEEDBACK, CODING)]
        self.subscriptions = {found["id"]: copy.deepcopy(found) for found in subscriptions}
        self.changes: list[tuple[str, Any]] = []

    def find_price(self, lookup_key: str) -> dict[str, Any] | None:
        return next((found for found in self.prices if found["lookup_key"] == lookup_key and found["active"]), None)

    def create_price(self, params: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("create price", params))
        for found in self.prices:
            if params.get("transfer_lookup_key") and found["lookup_key"] == params["lookup_key"]:
                found["lookup_key"] = None
        meter = params["recurring"]["meter"]
        created = price("price_complete_50", params["product"], params["unit_amount"], meter, params["lookup_key"])
        self.prices.append(created)
        return created

    def prices_of(self, product_id: str) -> list[dict[str, Any]]:
        return [found for found in self.prices if found["product"] == product_id]

    def subscriptions_on(self, price_id: str) -> list[dict[str, Any]]:
        return [
            found
            for found in self.subscriptions.values()
            if any(item["price"]["id"] == price_id for item in found["items"]["data"])
        ]

    def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("update", (subscription_id, params)))
        found = self.subscriptions[subscription_id]
        listed = {item["id"]: item for item in found["items"]["data"]}
        for change in params.get("items", []):
            new = next(found_price for found_price in self.prices if found_price["id"] == change["price"])
            if "id" in change:
                listed[change["id"]]["price"] = new
            else:
                found["items"]["data"].append({"id": f"si_{subscription_id}_new", "price": new})
        found["metadata"] = {**found["metadata"], **params.get("metadata", {})}
        return found


def account() -> FakeStripe:
    return FakeStripe(
        [
            subscription("sub_a", {"practice_id": "p-a", "tier": "complete"}, "flexible", OLD_COMPLETE),
            subscription("sub_b", {"practice_id": "p-b", "tier": "queries"}, "classic", FEEDBACK),
            subscription("sub_c", {"organization_id": "o-c"}, "flexible", OLD_COMPLETE, FEEDBACK, CODING),
            subscription(
                "sub_d", {"practice_id": "p-d", "tier": "complete"}, "flexible", OLD_COMPLETE, status="canceled"
            ),
            subscription("sub_e", {"practice_id": "p-e", "tier": "complete"}, "flexible", ARRANGED),
            subscription("sub_f", {"practice_id": "p-f", "tier": "coding"}, "flexible", CODING),
        ]
    )


def test_the_new_price_is_complete_s_listed_rate_under_complete_s_lookup_key():
    assert (COMPLETE_KEY, FEEDBACK_KEY, TIER_RATES_CENTS["complete"]) == (
        "bodha_chart_complete",
        "bodha_chart_queries",
        50,
    )


def test_a_dry_run_lists_every_move_and_changes_nothing():
    stripe = account()

    plan = plan_moves(stripe)

    assert stripe.changes == []
    assert [(move.subscription_id, move.action) for move in plan.moves] == [
        ("sub_a", REPLACE),
        ("sub_b", ADD),
        ("sub_c", REPLACE),
        ("sub_d", KEEP),
    ]
    assert plan_lines(plan) == [
        "Complete price: to be created at 50 cents per chart on meter mtr_complete",
        "retired Complete prices: price_complete_75",
        "Coding and feedback price: price_queries",
        "sub_a practice:p-a flexible: replace price_complete_75 with the new Complete price on item si_sub_a_0; "
        "charts reported before the move this period stay at the old rate",
        "sub_b practice:p-b classic: add the new Complete price beside the Coding and feedback price",
        "sub_c organization:o-c flexible: replace price_complete_75 with the new Complete price on item si_sub_c_0; "
        "charts reported before the move this period stay at the old rate",
        "sub_d practice:p-d flexible: nothing to move",
    ]


NEW_PRICE = "price_complete_50"
CREATED = {
    "product": "prod_complete",
    "currency": "usd",
    "unit_amount": 50,
    "billing_scheme": "per_unit",
    "recurring": {"interval": "month", "usage_type": "metered", "meter": COMPLETE_METER},
    "lookup_key": "bodha_chart_complete",
    "nickname": "complete at 50 cents per chart",
    "metadata": {"app": "bodha-assure", "tier": "complete"},
    "transfer_lookup_key": True,
}
REPLACED = {"proration_behavior": "create_prorations"}
ADDED = {"items": [{"price": NEW_PRICE}], "proration_behavior": "none", "metadata": {"tier": "complete"}}


def test_applying_creates_the_price_on_complete_s_meter_then_moves_each_subscription_without_new_charges():
    stripe = account()

    lines = apply_plan(stripe, plan_moves(stripe))

    assert lines == [
        f"created the Complete price {NEW_PRICE}; bodha_chart_complete now names it",
        "moved sub_a",
        "moved sub_b",
        "moved sub_c",
    ]
    assert stripe.changes == [
        ("create price", CREATED),
        ("update", ("sub_a", {"items": [{"id": "si_sub_a_0", "price": NEW_PRICE}], **REPLACED})),
        ("update", ("sub_b", ADDED)),
        ("update", ("sub_c", {"items": [{"id": "si_sub_c_0", "price": NEW_PRICE}], **REPLACED})),
    ]
    assert stripe.find_price(COMPLETE_KEY)["id"] == NEW_PRICE
    assert [item["price"]["id"] for item in stripe.subscriptions["sub_e"]["items"]["data"]] == ["price_complete_30"]


def test_running_again_after_the_move_finds_nothing_left_to_change():
    stripe = account()
    apply_plan(stripe, plan_moves(stripe))
    stripe.changes.clear()

    plan = plan_moves(stripe)

    assert plan.prices.current == "price_complete_50"
    assert plan_lines(plan)[0] == "Complete price: price_complete_50 (50 cents per chart on meter mtr_complete)"
    assert {move.action for move in plan.moves} == {KEEP}
    assert apply_plan(stripe, plan) == []
    assert stripe.changes == []


def test_a_subscription_already_billing_the_complete_meter_twice_is_held_for_a_person():
    doubled = price("price_complete_50", "prod_complete", 50, COMPLETE_METER)
    stripe = FakeStripe([subscription("sub_x", {"practice_id": "p-x"}, "flexible", OLD_COMPLETE, doubled)])

    [move] = plan_moves(stripe).moves

    assert move.action == HOLD
    with pytest.raises(MoveRefused):
        move_params(move, "price_complete_50")


def test_an_account_without_a_complete_price_is_refused_before_anything_is_read():
    stripe = FakeStripe([])
    stripe.prices = [found for found in stripe.prices if found["lookup_key"] != COMPLETE_KEY]

    with pytest.raises(MoveRefused, match="bodha_chart_complete"):
        plan_moves(stripe)


def test_the_command_needs_the_secret_key_from_the_environment(monkeypatch, capsys):
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    assert main([]) == 2
    assert "STRIPE_SECRET_KEY" in capsys.readouterr().err
