from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import VOIDED, Batch, Note
from app.models.upload_runs import UploadRun
from app.services.upload_runs import EARLIER, EARLIER_NAME, batch_key, batch_name, may_rename, runs_by_batch
from app.services.worklists import SORT_ORDERS, QueueFilter, queue_conditions, user_names

__all__ = ["BatchCounts", "note_batch", "queue_batches"]

READY, FAILED = "ready", "failed"
BEING_READ = ("queued", "reading")


@dataclass(frozen=True)
class BatchCounts:
    total: int
    ready: int
    reading: int
    failed: int


async def queue_batches(db: AsyncSession, actor: Actor, wanted: QueueFilter) -> list[dict[str, Any]]:
    unbatched = replace(wanted, batch=None)
    counts = await _counts(db, actor.practice_id, unbatched)
    if not counts:
        return []
    nexts = await _next_notes(db, actor.practice_id, unbatched)
    runs = await _runs(db, actor.practice_id, [key for key in counts if key is not None])
    names = await user_names(db, {run.created_by for run in runs if run.created_by})
    live = await _live_counts(db, actor.practice_id, [run.id for run in runs])
    items = [
        {
            **_run_view(run, names.get(run.created_by or ""), actor),
            **asdict(counts[run.id]),
            "next_note_id": nexts.get(run.id),
            "counts": live.get(run.id, {}),
        }
        for run in runs
    ]
    if None in counts:
        items.append({**_earlier_view(), **asdict(counts[None]), "next_note_id": nexts.get(None), "counts": {}})
    return items


async def note_batch(db: AsyncSession, note: Note, zone: ZoneInfo) -> dict[str, str] | None:
    run_id = (await runs_by_batch(db, {note.batch_id} if note.batch_id else set())).get(note.batch_id or "")
    if run_id is None:
        return None
    run = await db.get_one(UploadRun, run_id)
    names = await user_names(db, {run.created_by} if run.created_by else set())
    return {"id": run.id, "name": batch_name(run, names.get(run.created_by or ""), zone)}


async def _counts(db: AsyncSession, practice_id: str, wanted: QueueFilter) -> dict[str | None, BatchCounts]:
    noted = select(batch_key().label("batch"), Note.status.label("status"))
    listed = noted.where(*queue_conditions(practice_id, wanted)).subquery()
    status = listed.c.status
    rows = await db.execute(
        select(
            listed.c.batch,
            func.count(),
            func.count().filter(status == READY),
            func.count().filter(status.in_(BEING_READ)),
            func.count().filter(status == FAILED),
        ).group_by(listed.c.batch)
    )
    return {batch: BatchCounts(*figures) for batch, *figures in rows.tuples()}


async def _next_notes(db: AsyncSession, practice_id: str, wanted: QueueFilter) -> dict[str | None, str]:
    place = func.row_number().over(partition_by=batch_key(), order_by=SORT_ORDERS[wanted.sort])
    ranked = (
        select(batch_key().label("batch"), Note.id.label("note_id"), place.label("place"))
        .where(*queue_conditions(practice_id, wanted), Note.status == READY)
        .subquery()
    )
    rows = await db.execute(select(ranked.c.batch, ranked.c.note_id).where(ranked.c.place == 1))
    return dict(rows.tuples().all())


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


def _run_view(run: UploadRun, uploader: str | None, actor: Actor) -> dict[str, Any]:
    return {
        "id": run.id,
        "name": batch_name(run, uploader, actor.zone),
        "uploaded_by_name": uploader,
        "uploaded_at": run.created_at.isoformat(),
        "renamable": may_rename(actor, run),
    }


def _earlier_view() -> dict[str, Any]:
    return {"id": EARLIER, "name": EARLIER_NAME, "uploaded_by_name": None, "uploaded_at": None, "renamable": False}
