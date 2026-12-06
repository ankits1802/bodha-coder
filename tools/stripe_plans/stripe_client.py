from __future__ import annotations

from typing import Any

import stripe

__all__ = ["StripePlans"]

NETWORK_RETRIES = 2
PAGE = 100


class StripePlans:
    def __init__(self, secret_key: str) -> None:
        self._client = stripe.StripeClient(secret_key, max_network_retries=NETWORK_RETRIES)

    def find_price(self, lookup_key: str) -> dict[str, Any] | None:
        found = self._client.v1.prices.list({"lookup_keys": [lookup_key], "active": True, "limit": 1})
        return next((price.to_dict() for price in found.data), None)

    def create_price(self, params: dict[str, Any]) -> dict[str, Any]:
        return self._client.v1.prices.create(params).to_dict()

    def update_price(self, price_id: str, params: dict[str, Any]) -> dict[str, Any]:
        return self._client.v1.prices.update(price_id, params).to_dict()

    def prices_of(self, product_id: str) -> list[dict[str, Any]]:
        found = self._client.v1.prices.list({"product": product_id, "limit": PAGE})
        return [price.to_dict() for price in found.auto_paging_iter()]

    def subscriptions_on(self, price_id: str) -> list[dict[str, Any]]:
        found = self._client.v1.subscriptions.list({"price": price_id, "limit": PAGE})
        return [subscription.to_dict() for subscription in found.auto_paging_iter()]

    def subscription(self, subscription_id: str) -> dict[str, Any]:
        return self._client.v1.subscriptions.retrieve(subscription_id).to_dict()

    def update_subscription(self, subscription_id: str, params: dict[str, Any]) -> dict[str, Any]:
        return self._client.v1.subscriptions.update(subscription_id, params).to_dict()
