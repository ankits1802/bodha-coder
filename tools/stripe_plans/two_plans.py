from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Protocol

import stripe

from app.adapters.billing_contract import ChartPrice
from app.adapters.stripe_billing import (
    ORGANIZATION_KEY,
    PRACTICE_KEY,
    TIER_KEY,
    chart_key,
    object_id,
    price_meter,
    price_params,
)
from app.models.service_tiers import RETIRED_TIERS, TIER_RATES_CENTS

__all__ = [
    "ADD",
    "COMPLETE_KEY",
    "FEEDBACK_KEY",
    "HOLD",
    "KEEP",
    "KEY_PARAMS",
    "REPLACE",
    "Applied",
    "Move",
    "MovePlan",
    "MoveRefused",
    "PlanPrices",
    "PlanStripe",
    "apply_plan",
    "find_prices",
    "move_for",
    "move_params",
    "new_price_params",
    "plan_lines",
    "plan_moves",
]

COMPLETE = "complete"
FEEDBACK_RATE_CENTS = 50
COMPLETE_PRICE = ChartPrice(COMPLETE, TIER_RATES_CENTS[COMPLETE], standard=True)
COMPLETE_KEY = chart_key(COMPLETE_PRICE)
FEEDBACK_KEY = chart_key(ChartPrice(RETIRED_TIERS[0], FEEDBACK_RATE_CENTS, standard=True))
REPLACE, ADD, KEEP, HOLD = "replace", "add", "keep", "hold"
MOVING = (REPLACE, ADD)
ENDED_STATUSES = ("canceled", "incomplete_expired")
CLASSIC, FLEXIBLE = "classic", "flexible"
NO_PRORATION = "none"
PRORATIONS = {FLEXIBLE: "create_prorations", CLASSIC: NO_PRORATION}
NEW_PRICE = "the new Complete price"
KEY_PARAMS = {"lookup_key": COMPLETE_KEY, "transfer_lookup_key": True}
HELD_TWICE = "more than one item bills the Complete meter; move it by hand"
EARLIER_USAGE = {
    FLEXIBLE: "charts reported before the move this period stay at the old rate",
    CLASSIC: "charts reported before the move this period are not billed",
}


class MoveRefused(Exception):
    pass


class PlanStripe(Protocol):
    def find_price(self, lookup_key: str) -> dict[str, Any] | None: ...

    def create_price(self, params: dict[str, Any]) -> dict[str, Any]: ...

    def update_price(self, price_id: str, params: dict[str, Any]) -> dict[str, Any]: ...

    def prices_of(self, product_id: str) -> list[dict[str, Any]]: ...

    def subscriptions_on(self, price_id: str) -> list[dict[str, Any]]: ...

    def subscription(self, subscription_id: str) -> dict[str, Any]: ...

    def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PlanPrices:
    current: str | None
    named: str
    product: str
    meter: str
    retired: tuple[str, ...]
    feedback: str | None


@dataclass(frozen=True)
class Move:
    subscription_id: str
    owner: str
    billing_mode: str
    action: str = KEEP
    item_id: str | None = None
    old_price: str | None = None
    tier_metadata: bool = False


@dataclass(frozen=True)
class MovePlan:
    prices: PlanPrices
    moves: tuple[Move, ...]


@dataclass(frozen=True)
class Applied:
    lines: tuple[str, ...]
    held: tuple[str, ...]
    finished: bool


@dataclass(frozen=True)
class _Outcome:
    line: str
    held: bool = False


def find_prices(api: PlanStripe) -> PlanPrices:
    listed = api.find_price(COMPLETE_KEY)
    if listed is None:
        raise MoveRefused(f"no active Stripe price holds the lookup key {COMPLETE_KEY}")
    meter, product = price_meter(listed), object_id(listed.get("product"))
    if meter is None or product is None:
        raise MoveRefused(f"the price {listed['id']} is not a metered price of a product")
    on_meter = [price for price in api.prices_of(product) if price_meter(price) == meter]
    retired = tuple(price["id"] for price in on_meter if price.get("unit_amount") != COMPLETE_PRICE.rate_cents)
    feedback = api.find_price(FEEDBACK_KEY)
    current = _current_price(listed, on_meter)
    return PlanPrices(current, str(listed["id"]), product, meter, retired, feedback["id"] if feedback else None)


def _current_price(listed: Mapping[str, Any], on_meter: list[dict[str, Any]]) -> str | None:
    if listed.get("unit_amount") == COMPLETE_PRICE.rate_cents:
        return str(listed["id"])
    rate = COMPLETE_PRICE.rate_cents
    return next(
        (str(price["id"]) for price in on_meter if price.get("active") and price.get("unit_amount") == rate), None
    )


def plan_moves(api: PlanStripe) -> MovePlan:
    prices = find_prices(api)
    found: dict[str, Mapping[str, Any]] = {}
    for price_id in (*prices.retired, *([prices.feedback] if prices.feedback else [])):
        found.update((str(subscription["id"]), subscription) for subscription in api.subscriptions_on(price_id))
    return MovePlan(prices, tuple(move_for(found[key], prices) for key in sorted(found)))


def move_for(subscription: Mapping[str, Any], prices: PlanPrices) -> Move:
    metadata = subscription.get("metadata") or {}
    move = Move(
        subscription_id=str(subscription["id"]),
        owner=_owner(metadata),
        billing_mode=(subscription.get("billing_mode") or {}).get("type") or CLASSIC,
        tier_metadata=metadata.get(TIER_KEY) in RETIRED_TIERS,
    )
    if subscription.get("status") in ENDED_STATUSES:
        return move
    items = list((subscription.get("items") or {}).get("data") or [])
    on_meter = [item for item in items if price_meter(item.get("price")) == prices.meter]
    retired = [item for item in on_meter if object_id(item.get("price")) in prices.retired]
    if retired and len(on_meter) > 1:
        return replace(move, action=HOLD)
    if retired:
        return replace(move, action=REPLACE, item_id=str(retired[0]["id"]), old_price=object_id(retired[0]["price"]))
    on_feedback = any(object_id(item.get("price")) == prices.feedback for item in items)
    return replace(move, action=ADD) if on_feedback and not on_meter else move


def new_price_params(prices: PlanPrices) -> dict[str, Any]:
    params = price_params(COMPLETE_PRICE, prices.product, prices.meter)
    return {key: value for key, value in params.items() if key != "lookup_key"}


def move_params(move: Move, new_price: str) -> dict[str, Any]:
    metadata = {"metadata": {TIER_KEY: COMPLETE}} if move.tier_metadata else {}
    if move.action == REPLACE:
        item = {"id": move.item_id, "price": new_price}
        return {"items": [item], "proration_behavior": PRORATIONS.get(move.billing_mode, NO_PRORATION), **metadata}
    if move.action == ADD:
        return {"items": [{"price": new_price}], "proration_behavior": NO_PRORATION, **metadata}
    raise MoveRefused(f"{move.subscription_id} has nothing to move")


def plan_lines(plan: MovePlan) -> list[str]:
    prices, rate = plan.prices, COMPLETE_PRICE.rate_cents
    if prices.current:
        head = f"Complete price: {prices.current} ({rate} cents per chart on meter {prices.meter})"
    else:
        head = f"Complete price: to be created at {rate} cents per chart on meter {prices.meter}"
    return [
        head,
        _key_line(prices),
        f"retired Complete prices: {', '.join(prices.retired) or 'none'}",
        f"Coding and feedback price: {prices.feedback or 'none'}",
        *(_move_line(move, prices.current or NEW_PRICE) for move in plan.moves),
    ]


def apply_plan(api: PlanStripe, plan: MovePlan) -> Applied:
    prices = plan.prices
    current = prices.current or _create_price(api, prices)
    created = [] if prices.current else [f"created the Complete price {current} without a lookup key"]
    outcomes = [(move.subscription_id, _apply_move(api, move, prices, current)) for move in plan.moves]
    done = [(subscription_id, outcome) for subscription_id, outcome in outcomes if outcome is not None]
    lines = [*created, *(outcome.line for _, outcome in done)]
    held = [subscription_id for subscription_id, outcome in done if outcome.held]
    key_lines, finished = _move_key(api, prices, current, held)
    return Applied((*lines, *key_lines), tuple(held), finished)


def _create_price(api: PlanStripe, prices: PlanPrices) -> str:
    try:
        return str(api.create_price(new_price_params(prices))["id"])
    except stripe.StripeError as error:
        raise MoveRefused(f"the Complete price was not created ({_described(error)}); nothing moved") from error


def _apply_move(api: PlanStripe, move: Move, prices: PlanPrices, current: str) -> _Outcome | None:
    if move.action == KEEP:
        return None
    try:
        fresh = move_for(api.subscription(move.subscription_id), prices)
        if fresh.action == HOLD:
            return _Outcome(f"held {move.subscription_id}: {HELD_TWICE}", held=True)
        if fresh.action not in MOVING:
            return _Outcome(f"{move.subscription_id}: nothing left to move")
        api.update_subscription(fresh.subscription_id, move_params(fresh, current))
    except stripe.StripeError as error:
        return _Outcome(f"held {move.subscription_id}: Stripe refused it ({_described(error)})", held=True)
    return _Outcome(f"moved {move.subscription_id}")


def _move_key(api: PlanStripe, prices: PlanPrices, current: str, held: list[str]) -> tuple[list[str], bool]:
    if prices.named == current:
        return [f"lookup key {COMPLETE_KEY} already names {current}"], True
    if held:
        return _key_held(current, len(held)), False
    try:
        api.update_price(current, dict(KEY_PARAMS))
    except stripe.StripeError as error:
        failed = f"every subscription moved, but the lookup key {COMPLETE_KEY} did not ({_described(error)})"
        return [f"{failed}; run again with --apply"], False
    return [f"moved the lookup key {COMPLETE_KEY} from {prices.named} to {current}"], True


def _key_held(current: str, count: int) -> list[str]:
    return [
        f"lookup key {COMPLETE_KEY} not moved: {count} subscription(s) held; new Complete charts wait until it moves",
        f"to finish: in the Stripe Dashboard leave each subscription held for its items one item on the Complete meter,"
        f" at {current}; then run again with --apply, which retries the others and moves the key once none is held",
    ]


def _described(error: stripe.StripeError) -> str:
    code = f" {error.code}" if error.code else ""
    request = f", request {error.request_id}" if error.request_id else ""
    return f"{type(error).__name__}{code}{request}"


def _key_line(prices: PlanPrices) -> str:
    if prices.named == prices.current:
        return f"lookup key {COMPLETE_KEY}: {prices.named}"
    target = prices.current or NEW_PRICE
    return f"lookup key {COMPLETE_KEY}: {prices.named}; moves to {target} last, once no subscription is held"


def _move_line(move: Move, new_price: str) -> str:
    head = f"{move.subscription_id} {move.owner} {move.billing_mode}:"
    if move.action == REPLACE:
        usage = EARLIER_USAGE.get(move.billing_mode, EARLIER_USAGE[CLASSIC])
        return f"{head} replace {move.old_price} with {new_price} on item {move.item_id}; {usage}"
    if move.action == ADD:
        return f"{head} add {new_price} beside the Coding and feedback price"
    if move.action == HOLD:
        return f"{head} hold: {HELD_TWICE}"
    return f"{head} nothing to move"


def _owner(metadata: Mapping[str, Any]) -> str:
    if metadata.get(ORGANIZATION_KEY):
        return f"organization:{metadata[ORGANIZATION_KEY]}"
    return f"practice:{metadata.get(PRACTICE_KEY) or 'unknown'}"
