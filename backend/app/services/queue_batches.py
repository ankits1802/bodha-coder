from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import VOIDED, Batch, Note
from app.models.upload_runs import UploadRun
from app.services.upload_runs import (
    EARLIER,
    EARLIER_NAME,
    batch_name,
    may_rename,
    run_day,
    run_of_batch,
    runs_by_batch,
    upload_places,
)
from app.services.worklists import SORT_ORDERS, QueueFilter, queue_conditions, user_names

__all__ = ["BatchFigures", "note_batch", "queue_batches"]

READY, FAILED = "ready", "failed"
BEING_READ = ("queued", "reading")


@dataclass(frozen=True)
class BatchFigures:
    total: int
    ready: int
    reading: int
    failed: int
    next_note_id: str | None


async def queue_batches(db: AsyncSession, actor: Actor, wanted: QueueFilter) -> list[dict[str, Any]]:
    figures = await _figures(db, actor.practice_id, replace(wanted, batch=None))
    if not figures:
        return []
    runs = await _runs(db, actor.practice_id, [key for key in figures if key is not None])
    names = await user_names(db, {run.created_by for run in runs if run.created_by})
    places = await upload_places(db, actor.practice_id, runs, actor.zone)
    live = await _live_counts(db, actor.practice_id, [run.id for run in runs])
    items = [
        {
            **_run_view(run, names.get(run.created_by or ""), actor, places.get(run.id, 1)),
            **asdict(figures[run.id]),
            "counts": live.get(run.id, {}),
        }
        for run in runs
    ]
    if None in figures:
        items.append({**_earlier_view(), **asdict(figures[None]), "counts": {}})
    return items


async def note_batch(db: AsyncSession, note: Note, zone: ZoneInfo) -> dict[str, str] | None:
    run_id = (await runs_by_batch(db, {note.batch_id} if note.batch_id else set())).get(note.batch_id or "")
    if run_id is None:
        return None
    run = await db.get_one(UploadRun, run_id)
    names = await user_names(db, {run.created_by} if run.created_by else set())
    places = await upload_places(db, run.practice_id, [run], zone)
    name = batch_name(run, names.get(run.created_by or ""), zone, place=places.get(run.id, 1))
    return {"id": run.id, "name": name}


async def _figures(db: AsyncSession, practice_id: str, wanted: QueueFilter) -> dict[str | None, BatchFigures]:
    ready = Note.status == READY
    place = func.row_number().over(partition_by=(UploadRun.id, ready), order_by=SORT_ORDERS[wanted.sort])
    listed = (
        select(UploadRun.id.label("batch"), Note.id.label("note_id"), Note.status.label("status"), place.label("place"))
        .select_from(Note)
        .join(Batch, Batch.id == Note.batch_id)
        .outerjoin(UploadRun, run_of_batch())
        .where(*queue_conditions(practice_id, wanted))
        .subquery()
    )
    status = listed.c.status
    rows = await db.execute(
        select(
            listed.c.batch,
            func.count(),
            func.count().filter(status == READY),
            func.count().filter(status.in_(BEING_READ)),
            func.count().filter(status == FAILED),
            func.min(listed.c.note_id).filter(and_(status == READY, listed.c.place == 1)),
        ).group_by(listed.c.batch)
    )
    return {batch: BatchFigures(*figures) for batch, *figures in rows.tuples()}


async def _runs(db: AsyncSession, practice_id: str, run_ids: list[str]) -> list[UploadRun]:
    if not run_ids:
        return []
    query = select(UploadRun).where(UploadRun.practice_id == practice_id, UploadRun.id.in_(run_ids))
    return list((await db.scalars(query.order_by(UploadRun.created_at.desc(), UploadRun.id))).all())


async def _live_counts(db: AsyncSession, practice_id: str, run_ids: list[str]) -> dict[str, dict[str, int]]:
    if not run_ids:
        return {}
    rows = await db.execute(
        select(Batch.upload_run, Note.status, func.count())
        .join(Note, Note.batch_id == Batch.id)
        .where(Batch.practice_id == practice_id, Batch.upload_run.in_(run_ids), Note.status != VOIDED)
        .group_by(Batch.upload_run, Note.status)
    )
    found: dict[str, dict[str, int]] = {}
    for run_id, status, count in rows.tuples():
        found.setdefault(run_id, {})[status] = count
    return found


def _run_view(run: UploadRun, uploader: str | None, actor: Actor, place: int) -> dict[str, Any]:
    return {
        "id": run.id,
        "name": batch_name(run, uploader, actor.zone, place=place),
        "uploaded_by_name": uploader,
        "uploaded_on": run_day(run, actor.zone).isoformat(),
        "renamable": may_rename(actor, run),
    }


def _earlier_view() -> dict[str, Any]:
    return {"id": EARLIER, "name": EARLIER_NAME, "uploaded_by_name": None, "uploaded_on": None, "renamable": False}
