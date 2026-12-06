from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Analysis, Note, utcnow

QUEUED, RUNNING = "queued", "running"


async def requeue_interrupted(db: AsyncSession, analysis_id: str) -> None:
    analysis = await db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or analysis.status != RUNNING:
        return
    analysis.status, analysis.started_at = QUEUED, None
    analysis.attempts, analysis.requested_at = max(0, analysis.attempts - 1), utcnow()
    await db.execute(update(Note).where(Note.id == analysis.note_id, Note.status == "reading").values(status="queued"))
    await db.commit()


async def queue_counts(db: AsyncSession) -> tuple[int, int]:
    queued, running = (
        await db.execute(
            select(
                func.count().filter(Analysis.status == QUEUED, Analysis.requested_at <= utcnow()),
                func.count().filter(Analysis.status == RUNNING),
            ).where(Analysis.status.in_((QUEUED, RUNNING)))
        )
    ).one()
    return queued, running


async def fair_candidates(db: AsyncSession) -> list[str]:
    running = (
        select(Note.practice_id, func.count().label("running"))
        .join(Analysis, Analysis.note_id == Note.id)
        .where(Analysis.status == RUNNING)
        .group_by(Note.practice_id)
        .subquery()
    )
    oldest = (
        select(Analysis.id, Analysis.requested_at, Note.practice_id)
        .join(Note, Note.id == Analysis.note_id)
        .where(Analysis.status == QUEUED, Analysis.requested_at <= utcnow())
        .ext(distinct_on(Note.practice_id))
        .order_by(Note.practice_id, Analysis.requested_at, Analysis.id)
        .subquery()
    )
    rows = await db.scalars(
        select(oldest.c.id)
        .outerjoin(running, running.c.practice_id == oldest.c.practice_id)
        .order_by(func.coalesce(running.c.running, 0), oldest.c.requested_at, oldest.c.id)
    )
    return list(rows.all())
