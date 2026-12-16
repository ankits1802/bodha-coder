from __future__ import annotations

from dataclasses import asdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import Note
from app.services.queue_sections import figure_rows, section_figures
from app.services.visit_folders import FolderKind, folder_key, folder_view
from app.services.worklists import QueueFilter, queue_conditions

__all__ = ["queue_folders"]


async def queue_folders(db: AsyncSession, actor: Actor, wanted: QueueFilter, by: FolderKind) -> list[dict[str, Any]]:
    rows = figure_rows(folder_key(Note.service_date, by), wanted.sort).where(
        *queue_conditions(actor.practice_id, wanted)
    )
    figures = await section_figures(db, rows)
    return [{**folder_view(start, by), **asdict(figures[start])} for start in sorted(figures, reverse=True)]
