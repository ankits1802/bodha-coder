from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Iterable

from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["each_apart"]

logger = logging.getLogger("bodha.worker")


async def each_apart[T](db: AsyncSession, items: Iterable[T], work: Callable[[T], Awaitable[int]], *, job: str) -> int:
    done = 0
    first: Exception | None = None
    for item in items:
        try:
            done += await work(item)
        except Exception as error:
            await db.rollback()
            logger.error("one part of %s failed (%s); the rest go on", job, type(error).__name__)
            first = first or error
    if first is not None:
        raise first
    return done
