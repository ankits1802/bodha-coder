from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import dropwhile
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, and_, cast, func, select, text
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
    "batch_name",
    "in_batch",
    "may_rename",
    "practice_run",
    "refuse_other_run",
    "rename_run",
    "run_day",
    "run_of_batch",
    "runs_by_batch",
    "system_run",
    "upload_places",
    "upload_run",
]

EARLIER = "earlier"
EARLIER_NAME = "Earlier notes"
SYSTEM_NAMES = {EMAIL_CHANNEL: "Email intake", FOLDER_CHANNEL: "Watched folder", EHR_CHANNEL: "EHR pull"}
BATCH_RENAMED = "batch renamed"
NOT_THIS_UPLOAD = "this upload run belongs to another upload"
TITLES = frozenset({"dr", "mr", "mrs", "ms", "mx", "prof"})
CONTROL_CATEGORIES = frozenset({"Cc", "Cs"})
SHOWN_CLASSES = frozenset("LNPS")
NAME_NEEDED = "give the batch a name"
NO_CONTROL = "a batch name cannot hold tabs, line breaks or other control characters"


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
    if held is None or not _upload_of(held, owner):
        raise Invalid(NOT_THIS_UPLOAD)
    return run_id


async def refuse_other_run(db: AsyncSession, owner: RunOwner, client_run: str | None) -> None:
    held = await db.scalar(select(UploadRun).where(UploadRun.id == client_run)) if client_run else None
    if held is not None and not _upload_of(held, owner):
        raise Invalid(NOT_THIS_UPLOAD)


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


def run_of_batch() -> ColumnElement[bool]:
    return and_(Batch.upload_run == UploadRun.id, Batch.practice_id == UploadRun.practice_id)


def in_batch(practice_id: str, batch: str) -> ColumnElement[bool]:
    if batch == EARLIER:
        held = (
            select(Batch.id)
            .outerjoin(UploadRun, run_of_batch())
            .where(Batch.practice_id == practice_id, UploadRun.id.is_(None))
        )
    else:
        held = (
            select(Batch.id)
            .join(UploadRun, run_of_batch())
            .where(UploadRun.id == batch, UploadRun.practice_id == practice_id)
        )
    return Note.batch_id.in_(held)


async def runs_by_batch(db: AsyncSession, batch_ids: set[str]) -> dict[str, str]:
    if not batch_ids:
        return {}
    rows = await db.execute(
        select(Batch.id, UploadRun.id).join(UploadRun, run_of_batch()).where(Batch.id.in_(batch_ids))
    )
    return dict(rows.tuples().all())


def run_day(run: UploadRun, zone: ZoneInfo) -> date:
    return run.day or run.created_at.astimezone(zone).date()


def batch_name(run: UploadRun, uploader: str | None, zone: ZoneInfo, *, place: int = 1) -> str:
    if run.name:
        return run.name
    day = short_day(run_day(run, zone))
    if run.channel in SYSTEM_NAMES:
        return f"{SYSTEM_NAMES[run.channel]} · {day}"
    first = _first_name(uploader)
    named = f"{first}'s batch · {day}" if first else f"Batch · {day}"
    return named if place == 1 else f"{named} · {place}"


async def upload_places(
    db: AsyncSession, practice_id: str, runs: Sequence[UploadRun], zone: ZoneInfo
) -> dict[str, int]:
    unnamed = [run for run in runs if run.channel == UPLOAD_CHANNEL and run.created_by and not run.name]
    if not unnamed:
        return {}
    local_day = cast(func.timezone(zone.key, UploadRun.created_at), Date)
    place = func.row_number().over(
        partition_by=(UploadRun.created_by, UploadRun.project_id, local_day),
        order_by=(UploadRun.created_at, UploadRun.id),
    )
    ranked = (
        select(UploadRun.id.label("run_id"), place.label("place"))
        .where(
            UploadRun.practice_id == practice_id,
            UploadRun.channel == UPLOAD_CHANNEL,
            UploadRun.created_by.in_(sorted({run.created_by for run in unnamed if run.created_by})),
            local_day.in_(sorted({run_day(run, zone) for run in unnamed})),
            select(Batch.id).where(run_of_batch()).exists(),
        )
        .subquery()
    )
    wanted = [run.id for run in unnamed]
    rows = await db.execute(select(ranked.c.run_id, ranked.c.place).where(ranked.c.run_id.in_(wanted)))
    return dict(rows.tuples().all())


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
    run.name = _cleaned_name(name)
    record_activity(db, actor, BATCH_RENAMED, practice_id=run.practice_id, detail=f"batch {run.id} renamed")
    await db.commit()
    await db.refresh(run)
    return run


def _cleaned_name(name: str) -> str:
    cleaned = name.strip()
    if any(unicodedata.category(character) in CONTROL_CATEGORIES for character in cleaned):
        raise Invalid(NO_CONTROL)
    if not any(unicodedata.category(character)[0] in SHOWN_CLASSES for character in cleaned):
        raise Invalid(NAME_NEEDED)
    if len(cleaned) > BATCH_NAME_LENGTH:
        raise Invalid(f"keep the batch name to {BATCH_NAME_LENGTH} characters")
    return cleaned


def _first_name(uploader: str | None) -> str | None:
    handle = (uploader or "").split("@", 1)[0]
    return next(dropwhile(_is_title, handle.split()), None)


def _is_title(word: str) -> bool:
    return word.rstrip(".").casefold() in TITLES


def _owner_of(run: UploadRun) -> RunOwner | None:
    if run.created_by is None:
        return None
    return RunOwner(run.practice_id, run.created_by, run.project_id)


def _upload_of(run: UploadRun, owner: RunOwner) -> bool:
    return _owner_of(run) == owner and run.channel == UPLOAD_CHANNEL
