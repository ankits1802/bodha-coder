from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.transcription import SCAN_PAGE_CAP
from app.core.errors import Conflict
from app.models import Note, Practice, SourceRead, utcnow
from app.models.file_reads import FileRead

__all__ = ["TRIAL_FILES_A_DAY", "ensure_trial_room", "scanned_page_cap", "trial_has_room"]

TRIAL_FILES_A_DAY = 10_000
TRIAL_WINDOW = timedelta(hours=24)
TRIAL = "trial"
TRIAL_FULL = f"a trial reads up to {TRIAL_FILES_A_DAY:,} files in 24 hours; add these later or choose a plan"


async def ensure_trial_room(db: AsyncSession, practice: Practice, adding: int) -> None:
    if not await trial_has_room(db, practice, adding):
        raise Conflict(TRIAL_FULL)


async def trial_has_room(db: AsyncSession, practice: Practice, adding: int = 1) -> bool:
    if practice.status != TRIAL:
        return True
    return await _files_today(db, practice.id) + adding <= TRIAL_FILES_A_DAY


async def scanned_page_cap(db: AsyncSession, practice_id: str) -> int | None:
    status = await db.scalar(select(Practice.status).where(Practice.id == practice_id))
    return SCAN_PAGE_CAP if status == TRIAL else None


async def _files_today(db: AsyncSession, practice_id: str) -> int:
    since = utcnow() - TRIAL_WINDOW
    read, split, added = [
        await db.scalar(
            select(func.count()).select_from(table).where(table.practice_id == practice_id, table.created_at > since)
        )
        for table in (FileRead, SourceRead, Note)
    ]
    return max((read or 0) + (split or 0), added or 0)
