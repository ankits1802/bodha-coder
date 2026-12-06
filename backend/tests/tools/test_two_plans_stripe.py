from __future__ import annotations

import copy
from typing import Any

import pytest
import stripe
from move_to_two_plans import DRY_RUN, main
from two_plans import (
    ADD,
    COMPLETE_KEY,
    FEEDBACK_KEY,
    HOLD,
    KEEP,
    KEY_PARAMS,
    REPLACE,
    Applied,
    MoveRefused,
    apply_plan,
    move_params,
    plan_lines,
    plan_moves,
)

from app.models.service_tiers import TIER_RATES_CENTS

COMPLETE_METER = "mtr_complete"
NEW_PRICE = "price_complete_50"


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
        self.refused: set[str] = set()

    def find_price(self, lookup_key: str) -> dict[str, Any] | None:
        return next((found for found in self.prices if found["lookup_key"] == lookup_key and found["active"]), None)

    def create_price(self, params: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("create price", params))
        meter = params["recurring"]["meter"]
        created = price(NEW_PRICE, params["product"], params["unit_amount"], meter, params.get("lookup_key"))
        self.prices.append(created)
        return created

    def update_price(self, price_id: str, params: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("update price", (price_id, params)))
        for found in self.prices:
            if params.get("transfer_lookup_key") and found["lookup_key"] == params["lookup_key"]:
                found["lookup_key"] = None
        changed = next(found for found in self.prices if found["id"] == price_id)
        changed["lookup_key"] = params["lookup_key"]
        return changed

    def prices_of(self, product_id: str) -> list[dict[str, Any]]:
        return [found for found in self.prices if found["product"] == product_id]

    def subscriptions_on(self, price_id: str) -> list[dict[str, Any]]:
        return [
            found
            for found in self.subscriptions.values()
            if any(item["price"]["id"] == price_id for item in found["items"]["data"])
        ]

    def subscription(self, subscription_id: str) -> dict[str, Any]:
        return copy.deepcopy(self.subscriptions[subscription_id])

    def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        if subscription_id in self.refused:
            raise stripe.InvalidRequestError("No such subscription", "id", code="resource_missing")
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


CREATED = {
    "product": "prod_complete",
    "currency": "usd",
    "unit_amount": 50,
    "billing_scheme": "per_unit",
    "recurring": {"interval": "month", "usage_type": "metered", "meter": COMPLETE_METER},
    "nickname": "complete at 50 cents per chart",
    "metadata": {"app": "bodha-assure", "tier": "complete"},
}
REPLACED = {"proration_behavior": "create_prorations"}
ADDED = {"items": [{"price": NEW_PRICE}], "proration_behavior": "none", "metadata": {"tier": "complete"}}
KEY_MOVED = ("update price", (NEW_PRICE, {"lookup_key": "bodha_chart_complete", "transfer_lookup_key": True}))
HELD_KEY = "lookup key bodha_chart_complete not moved: 1 subscription(s) held; new Complete charts wait until it moves"


def _replaced(subscription_id: str) -> tuple[str, Any]:
    return ("update", (subscription_id, {"items": [{"id": f"si_{subscription_id}_0", "price": NEW_PRICE}], **REPLACED}))


def test_the_new_price_is_complete_s_listed_rate_under_complete_s_lookup_key():
    assert (COMPLETE_KEY, FEEDBACK_KEY, TIER_RATES_CENTS["complete"]) == (
        "bodha_chart_complete",
        "bodha_chart_queries",
        50,
    )
    assert KEY_PARAMS == {"lookup_key": "bodha_chart_complete", "transfer_lookup_key": True}


def test_a_dry_run_lists_every_move_and_changes_nothing():
    stripe_account = account()

    plan = plan_moves(stripe_account)

    assert stripe_account.changes == []
    assert [(move.subscription_id, move.action) for move in plan.moves] == [
        ("sub_a", REPLACE),
        ("sub_b", ADD),
        ("sub_c", REPLACE),
        ("sub_d", KEEP),
    ]
    assert plan_lines(plan) == [
        "Complete price: to be created at 50 cents per chart on meter mtr_complete",
        "lookup key bodha_chart_complete: price_complete_75; moves to the new Complete price last, "
        "once no subscription is held",
        "retired Complete prices: price_complete_75",
        "Coding and feedback price: price_queries",
        "sub_a practice:p-a flexible: replace price_complete_75 with the new Complete price on item si_sub_a_0; "
        "charts reported before the move this period stay at the old rate",
        "sub_b practice:p-b classic: add the new Complete price beside the Coding and feedback price",
        "sub_c organization:o-c flexible: replace price_complete_75 with the new Complete price on item si_sub_c_0; "
        "charts reported before the move this period stay at the old rate",
        "sub_d practice:p-d flexible: nothing to move",
    ]


def test_applying_creates_the_price_moves_each_subscription_and_only_then_moves_the_lookup_key():
    stripe_account = account()

    applied = apply_plan(stripe_account, plan_moves(stripe_account))

    assert applied == Applied(
        (
            f"created the Complete price {NEW_PRICE} without a lookup key",
            "moved sub_a",
            "moved sub_b",
            "moved sub_c",
            f"moved the lookup key bodha_chart_complete from price_complete_75 to {NEW_PRICE}",
        ),
        held=(),
        finished=True,
    )
    assert stripe_account.changes == [
        ("create price", CREATED),
        _replaced("sub_a"),
        ("update", ("sub_b", ADDED)),
        _replaced("sub_c"),
        KEY_MOVED,
    ]
    assert stripe_account.find_price(COMPLETE_KEY)["id"] == NEW_PRICE
    assert [item["price"]["id"] for item in stripe_account.subscriptions["sub_e"]["items"]["data"]] == [
        "price_complete_30"
    ]


def test_running_again_after_the_move_finds_nothing_left_to_change():
    stripe_account = account()
    apply_plan(stripe_account, plan_moves(stripe_account))
    stripe_account.changes.clear()

    plan = plan_moves(stripe_account)

    assert (plan.prices.current, plan.prices.named) == (NEW_PRICE, NEW_PRICE)
    assert plan_lines(plan)[:2] == [
        f"Complete price: {NEW_PRICE} (50 cents per chart on meter mtr_complete)",
        f"lookup key bodha_chart_complete: {NEW_PRICE}",
    ]
    assert {move.action for move in plan.moves} == {KEEP}
    assert apply_plan(stripe_account, plan) == Applied(
        (f"lookup key bodha_chart_complete already names {NEW_PRICE}",), held=(), finished=True
    )
    assert stripe_account.changes == []


def test_a_stripe_error_holds_that_subscription_the_rest_move_and_the_lookup_key_stays_until_a_clean_run():
    stripe_account = account()
    stripe_account.refused = {"sub_b"}

    applied = apply_plan(stripe_account, plan_moves(stripe_account))

    assert applied.held == ("sub_b",)
    assert not applied.finished
    assert applied.lines[1:5] == (
        "moved sub_a",
        "held sub_b: Stripe refused it (InvalidRequestError resource_missing)",
        "moved sub_c",
        HELD_KEY,
    )
    assert stripe_account.changes == [("create price", CREATED), _replaced("sub_a"), _replaced("sub_c")]
    assert stripe_account.find_price(COMPLETE_KEY)["id"] == "price_complete_75"

    stripe_account.refused.clear()
    stripe_account.changes.clear()
    plan = plan_moves(stripe_account)
    again = apply_plan(stripe_account, plan)

    assert (plan.prices.current, plan.prices.named) == (NEW_PRICE, "price_complete_75")
    assert again.lines == (
        "moved sub_b",
        f"moved the lookup key bodha_chart_complete from price_complete_75 to {NEW_PRICE}",
    )
    assert again.finished
    assert stripe_account.changes == [("update", ("sub_b", ADDED)), KEY_MOVED]


def test_each_subscription_is_read_again_just_before_it_is_changed():
    stripe_account = account()
    plan = plan_moves(stripe_account)
    stripe_account.subscriptions["sub_a"]["status"] = "canceled"

    applied = apply_plan(stripe_account, plan)

    assert applied.lines[1] == "sub_a: nothing left to move"
    assert [change[1][0] for change in stripe_account.changes if change[0] == "update"] == ["sub_b", "sub_c"]
    assert applied.finished


def test_a_subscription_already_billing_the_complete_meter_twice_is_held_and_keeps_the_lookup_key_where_it_is():
    doubled = price("price_complete_50_by_hand", "prod_complete", 50, COMPLETE_METER)
    stripe_account = FakeStripe([subscription("sub_x", {"practice_id": "p-x"}, "flexible", OLD_COMPLETE, doubled)])

    plan = plan_moves(stripe_account)
    applied = apply_plan(stripe_account, plan)

    assert [move.action for move in plan.moves] == [HOLD]
    with pytest.raises(MoveRefused):
        move_params(plan.moves[0], NEW_PRICE)
    assert applied.held == ("sub_x",)
    assert applied.lines[1:3] == ("held sub_x: more than one item bills the Complete meter; move it by hand", HELD_KEY)
    assert [change[0] for change in stripe_account.changes] == ["create price"]
    assert stripe_account.find_price(COMPLETE_KEY)["id"] == "price_complete_75"


def test_an_account_without_a_complete_price_is_refused_before_anything_is_read():
    stripe_account = FakeStripe([])
    stripe_account.prices = [found for found in stripe_account.prices if found["lookup_key"] != COMPLETE_KEY]

    with pytest.raises(MoveRefused, match="bodha_chart_complete"):
        plan_moves(stripe_account)


def test_the_command_needs_the_secret_key_from_the_environment(monkeypatch, capsys):
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    assert main([]) == 2
    assert "STRIPE_SECRET_KEY" in capsys.readouterr().err


def test_the_command_fails_while_a_subscription_is_held_and_succeeds_once_none_is(monkeypatch, capsys):
    stripe_account = account()
    stripe_account.refused = {"sub_b"}
    monkeypatch.setenv("STRIPE_SECRET_KEY", "placeholder")
    monkeypatch.setattr("stripe_client.StripePlans", lambda key: stripe_account)

    assert main([]) == 0
    assert capsys.readouterr().out.endswith(f"{DRY_RUN}\n")
    assert stripe_account.changes == []
    assert main(["--apply"]) == 1
    stripe_account.refused.clear()
    assert main(["--apply"]) == 0
    assert main([]) == 0
    assert "lookup key bodha_chart_complete: price_complete_50\n" in capsys.readouterr().out
