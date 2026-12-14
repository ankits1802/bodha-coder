from __future__ import annotations

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import short_day, today_in, zone_named
from app.core.deps import Actor
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.roles import NOTE_KEEPERS
from app.models import Batch, Note, Practice, new_id
from app.models.upload_runs import (
    BATCH_NAME_LENGTH,
    EHR_CHANNEL,
    EMAIL_CHANNEL,
    FOLDER_CHANNEL,
    SYSTEM_RUN_DAY,
    UPLOAD_CHANNEL,
    UploadRun,
)
from app.services.audit_log import record_activity

__all__ = [
    "BATCH_RENAMED",
    "EARLIER",
    "EARLIER_NAME",
    "RunOwner",
    "batch_key",
    "batch_name",
    "in_batch",
    "may_rename",
    "practice_run",
    "rename_run",
    "runs_by_batch",
    "system_run",
    "upload_run",
]

EARLIER = "earlier"
EARLIER_NAME = "Earlier notes"
SYSTEM_NAMES = {EMAIL_CHANNEL: "Email intake", FOLDER_CHANNEL: "Watched folder", EHR_CHANNEL: "EHR pull"}
BATCH_RENAMED = "batch renamed"
NOT_THIS_UPLOAD = "this upload run belongs to another upload"


@dataclass(frozen=True)
class RunOwner:
    practice_id: str
    user_id: str
    project_id: str | None = None


async def upload_run(db: AsyncSession, owner: RunOwner, client_run: str | None) -> str:
    run_id = client_run or new_id()
    values = {
        "id": run_id,
        "practice_id": owner.practice_id,
        "channel": UPLOAD_CHANNEL,
        "created_by": owner.user_id,
        "project_id": owner.project_id,
    }
    await db.execute(insert(UploadRun).values(**values).on_conflict_do_nothing(index_elements=["id"]))
    held = await db.scalar(select(UploadRun).where(UploadRun.id == run_id))
    if held is None or _owner_of(held) != owner or held.channel != UPLOAD_CHANNEL:
        raise Invalid(NOT_THIS_UPLOAD)
    return run_id


async def system_run(db: AsyncSession, practice: Practice, channel: str) -> str:
    day = today_in(zone_named(practice.time_zone))
    values = {"id": new_id(), "practice_id": practice.id, "channel": channel, "day": day}
    await db.execute(
        insert(UploadRun)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["practice_id", "channel", "day"], index_where=text(SYSTEM_RUN_DAY))
    )
    found = await db.scalar(
        select(UploadRun.id).where(
            UploadRun.practice_id == practice.id, UploadRun.channel == channel, UploadRun.day == day
        )
    )
    if found is None:
        raise RuntimeError(f"the {channel} run of {day} was not kept")
    return found


def batch_key() -> ColumnElement[str | None]:
    run_of_batch = and_(Batch.upload_run == UploadRun.id, Batch.practice_id == UploadRun.practice_id)
    found = select(UploadRun.id).join(Batch, run_of_batch).where(Batch.id == Note.batch_id)
    return found.correlate(Note).scalar_subquery()


def in_batch(batch: str) -> ColumnElement[bool]:
    key = batch_key()
    return key.is_(None) if batch == EARLIER else key == batch


async def runs_by_batch(db: AsyncSession, batch_ids: set[str]) -> dict[str, str]:
    if not batch_ids:
        return {}
    run_of_batch = and_(Batch.upload_run == UploadRun.id, Batch.practice_id == UploadRun.practice_id)
    rows = await db.execute(select(Batch.id, UploadRun.id).join(UploadRun, run_of_batch).where(Batch.id.in_(batch_ids)))
    return dict(rows.tuples().all())


def batch_name(run: UploadRun, uploader: str | None, zone: ZoneInfo) -> str:
    if run.name:
        return run.name
    day = short_day(run.day or run.created_at.astimezone(zone).date())
    if run.channel in SYSTEM_NAMES:
        return f"{SYSTEM_NAMES[run.channel]} · {day}"
    first = (uploader or "").split()
    return f"{first[0]}'s batch · {day}" if first else f"Batch · {day}"


def may_rename(actor: Actor, run: UploadRun) -> bool:
    return actor.role in NOTE_KEEPERS or run.created_by == actor.user.id


async def practice_run(db: AsyncSession, actor: Actor, run_id: str) -> UploadRun:
    run = await db.scalar(select(UploadRun).where(UploadRun.id == run_id, UploadRun.practice_id == actor.practice_id))
    if run is None:
        raise NotFound("batch not found")
    return run


async def rename_run(db: AsyncSession, actor: Actor, run_id: str, name: str) -> UploadRun:
    run = await practice_run(db, actor, run_id)
    if not may_rename(actor, run):
        raise Forbidden("only the person who uploaded a batch, an admin or a coder renames it")
    cleaned = name.strip()
    if not cleaned:
        raise Invalid("give the batch a name")
    if len(cleaned) > BATCH_NAME_LENGTH:
        raise Invalid(f"keep the batch name to {BATCH_NAME_LENGTH} characters")
    run.name = cleaned
    record_activity(db, actor, BATCH_RENAMED, practice_id=run.practice_id, detail=f"batch {run.id} renamed")
    await db.commit()
    await db.refresh(run)
    return run


def _owner_of(run: UploadRun) -> RunOwner | None:
    if run.created_by is None:
        return None
    return RunOwner(run.practice_id, run.created_by, run.project_id)
