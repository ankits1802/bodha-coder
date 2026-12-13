from __future__ import annotations

import asyncio
from collections.abc import Awaitable

__all__ = ["HELD_LOCK_SECONDS", "SteppedClock", "promptly"]

HELD_LOCK_SECONDS = 10
CLOCK_START = 1_000.0


class SteppedClock:
    def __init__(self, now: float = CLOCK_START) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


async def promptly[T](waiting: Awaitable[T]) -> T:
    return await asyncio.wait_for(waiting, timeout=HELD_LOCK_SECONDS)
