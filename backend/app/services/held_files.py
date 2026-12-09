from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import violated_constraint
from app.models import VOIDED, Note

__all__ = ["HELD_FILE_INDEX", "held_digests", "unless_held"]

HELD_FILE_INDEX = "uq_notes_practice_file"


async def held_digests(db: AsyncSession, practice_id: str, digests: Collection[str]) -> set[str]:
    rows = await db.scalars(
        select(Note.file_sha256).where(
            Note.practice_id == practice_id, Note.file_sha256.in_(sorted(digests)), Note.status != VOIDED
        )
    )
    return set(rows.all())


async def unless_held(db: AsyncSession, insert: Callable[[], Awaitable[object]]) -> bool:
    try:
        async with db.begin_nested():
            await insert()
            await db.flush()
    except IntegrityError as error:
        if violated_constraint(error) != HELD_FILE_INDEX:
            raise
        return False
    return True
