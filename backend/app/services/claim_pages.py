from __future__ import annotations

from collections.abc import Awaitable, Callable, Hashable, Sequence

from app.services.billing import ROW_LIMIT

__all__ = ["PAGE", "read_until_full"]

PAGE = ROW_LIMIT


async def read_until_full[Row, Kept](
    read: Callable[[int, int], Awaitable[Sequence[Row]]],
    keep: Callable[[list[Row]], Awaitable[Sequence[Kept]]],
    *,
    key: Callable[[Row], Hashable],
) -> list[Kept]:
    kept: list[Kept] = []
    seen: set[Hashable] = set()
    offset = 0
    while True:
        page = await read(offset, PAGE)
        fresh = [row for row in page if key(row) not in seen]
        if fresh:
            kept.extend(await keep(fresh))
        if len(page) < PAGE or len(kept) >= PAGE:
            return kept[:PAGE]
        offset += len(page)
        seen.update(key(row) for row in fresh)
