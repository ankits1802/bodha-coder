from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import violated_constraint
from app.models import VOIDED, Note
from app.services.audit_guard import in_scope

__all__ = ["HELD_FILE_INDEX", "held_digests", "holder_of", "unless_held"]

HELD_FILE_INDEX = "uq_notes_scope_file"


async def held_digests(
    db: AsyncSession, practice_id: str, digests: Collection[str], *, project_id: str | None
) -> set[str]:
    rows = await db.scalars(
        select(Note.file_sha256).where(
            Note.practice_id == practice_id,
            Note.file_sha256.in_(sorted(digests)),
            Note.status != VOIDED,
            in_scope(project_id),
        )
    )
    return set(rows.all())


async def holder_of(db: AsyncSession, practice_id: str, sha256: str, *, project_id: str | None) -> str | None:
    return await db.scalar(
        select(Note.id).where(
            Note.practice_id == practice_id,
            Note.file_sha256 == sha256,
            Note.status != VOIDED,
            in_scope(project_id),
        )
    )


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
