from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note
from app.services.worklists import SORT_ORDERS

__all__ = ["SectionFigures", "figure_rows", "section_figures"]

READY, FAILED = "ready", "failed"
BEING_READ = ("queued", "reading")


@dataclass(frozen=True)
class SectionFigures:
    total: int
    ready: int
    reading: int
    failed: int
    next_note_id: str | None


def figure_rows(section: ColumnElement[Any], sort: str) -> Select[Any]:
    ready = Note.status == READY
    place = func.row_number().over(partition_by=(section, ready), order_by=SORT_ORDERS[sort])
    return select(section.label("section"), Note.id.label("note_id"), Note.status.label("status"), place.label("place"))


async def section_figures(db: AsyncSession, rows: Select[Any]) -> dict[Any, SectionFigures]:
    listed = rows.subquery()
    status = listed.c.status
    found = await db.execute(
        select(
            listed.c.section,
            func.count(),
            func.count().filter(status == READY),
            func.count().filter(status.in_(BEING_READ)),
            func.count().filter(status == FAILED),
            func.min(listed.c.note_id).filter(and_(status == READY, listed.c.place == 1)),
        ).group_by(listed.c.section)
    )
    return {section: SectionFigures(*figures) for section, *figures in found.tuples()}
