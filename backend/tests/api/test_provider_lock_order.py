from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import event

from app.core.db import engine
from tests.api.billing_helpers import practice_on_plan, provider_body

PROVIDER_ROW = "provider row"
PRACTICE_ROW = "practice row"
ROW_LOCKS = (
    (PROVIDER_ROW, re.compile(r"\bFROM providers\b.*\bFOR (NO KEY )?UPDATE\b|^UPDATE providers\b", re.DOTALL)),
    (PRACTICE_ROW, re.compile(r"\bFROM practices\b.*\bFOR (NO KEY )?UPDATE\b|^UPDATE practices\b", re.DOTALL)),
)


@contextmanager
def lock_order() -> Iterator[list[str]]:
    order: list[str] = []

    def locking(**sent: Any) -> None:
        order.extend(row for row, lock in ROW_LOCKS if lock.search(sent["statement"]))

    event.listen(engine.sync_engine, "before_cursor_execute", locking, named=True)
    try:
        yield order
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", locking)


def provider_locked_first(order: list[str]) -> bool:
    return PRACTICE_ROW in order and order[0] == PROVIDER_ROW


async def test_reactivating_and_removing_a_provider_lock_the_provider_before_the_practice(harness):
    practice = await practice_on_plan(harness, "trial")
    body = provider_body(active=False)
    created = await harness.client.post("/api/providers", headers=practice.admin, json=body)
    path = f"/api/providers/{created.json()['id']}"

    with lock_order() as reactivating:
        reactivated = await harness.client.put(path, headers=practice.admin, json={**body, "active": True})
    with lock_order() as removing:
        removed = await harness.client.delete(path, headers=practice.admin)

    assert [created.status_code, reactivated.status_code, removed.status_code] == [200, 204, 200]
    assert provider_locked_first(reactivating), reactivating
    assert provider_locked_first(removing), removing
