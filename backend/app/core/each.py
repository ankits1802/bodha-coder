from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["all_or_none", "each_apart"]

logger = logging.getLogger("bodha.worker")


async def all_or_none[T](work: Sequence[Coroutine[Any, Any, T]]) -> list[T]:
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(item) for item in work]
    except ExceptionGroup as failed:
        raise failed.exceptions[0] from failed
    return [task.result() for task in tasks]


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
