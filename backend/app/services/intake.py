from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_listing import ListingStore
from app.core.calendar import zone_named
from app.core.db import exclusive_job
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.each import each_apart
from app.core.errors import AppError, Invalid, Unavailable
from app.models import Practice
from app.models.upload_runs import FOLDER_CHANNEL
from app.services.audit_log import record_activity
from app.services.file_reads import FieldReader, stored_answer
from app.services.intake_arrivals import Arrivals, intake_batches, named_arrivals, readable_upload
from app.services.intake_inbox import KEPT_SUFFIX, InboxGroup, move_out_of_inbox, sort_inbox
from app.services.intake_settings import PROCESSED, REJECTED, IntakeConfig, inbox_prefix, intake_config
from app.services.note_files import page_texts
from app.services.payer_matching import PayerRef, confident_payer, payer_of, payer_refs
from app.services.several_notes import settled_digests, waits_for_a_person
from app.services.source_files import Arrival, hold_arrival
from app.services.trial_limits import trial_has_room
from app.services.upload_matching import named_codes_text
from app.services.uploads import INTAKE_ACTOR, OpenBatches, UploadFile, UploadPlan, create_intake_upload, file_digest

__all__ = ["ALREADY_UPLOADED", "accepts_intake", "poll_intake"]

INTAKE_DONE = "intake processed"
REASON_TYPE = "text/plain; charset=utf-8"
ALREADY_UPLOADED = "this note was already uploaded"


@dataclass(frozen=True)
class Stamp:
    inbox: str
    at: datetime
    day: date


@dataclass(frozen=True)
class IntakeRun:
    practice: Practice
    config: IntakeConfig
    stamp: Stamp
    payers: Sequence[PayerRef]
    checked: bool


async def poll_intake(
    db: AsyncSession, store: ListingStore, now: datetime, *, fields: FieldReader | None = None
) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")

    async def poll(practice_id: str) -> int:
        return await _locked_poll(db, store, await db.get_one(Practice, practice_id), now, fields=fields)

    waiting = [practice.id for practice in await _intake_practices(db, now)]
    return await each_apart(db, waiting, poll, job="intake")


async def _intake_practices(db: AsyncSession, now: datetime) -> list[Practice]:
    rows = (
        await db.scalars(
            select(Practice)
            .where(Practice.status.in_(ACTIVE_PRACTICE_STATUSES), Practice.intake["enabled"].as_boolean().is_(True))
            .order_by(Practice.created_at, Practice.id)
        )
    ).all()
    return [practice for practice in rows if accepts_intake(practice, now)]


def accepts_intake(practice: Practice, now: datetime) -> bool:
    if practice.status not in ACTIVE_PRACTICE_STATUSES:
        return False
    return practice.renews_on is None or practice.renews_on >= now.astimezone(zone_named(practice.time_zone)).date()


async def _locked_poll(
    db: AsyncSession, store: ListingStore, practice: Practice, now: datetime, *, fields: FieldReader | None
) -> int:
    async with exclusive_job(db, f"intake:{practice.id}") as held:
        if not held or not await trial_has_room(db, practice):
            return 0
        return await _poll_practice(db, store, practice, now, fields=fields)


async def _poll_practice(
    db: AsyncSession, store: ListingStore, practice: Practice, now: datetime, *, fields: FieldReader | None
) -> int:
    config = intake_config(practice)
    inbox = inbox_prefix(practice.id, config)
    stamp = Stamp(inbox, now, now.astimezone(zone_named(practice.time_zone)).date())
    arrived = await named_arrivals(db, store, practice, Arrivals(inbox, config, stamp.day), fields=fields)
    found = sort_inbox(inbox, arrived, config, stamp.day)
    if not found.groups and not found.rejects:
        return 0
    counts: Counter[str] = Counter(rejected=len(found.rejects))
    for key, reason in found.rejects:
        await _reject(store, stamp, key, await store.get(key), reason)
    run = IntakeRun(practice, config, stamp, payer_refs(practice), fields is not None)
    for group in found.groups:
        counts += await _ingest(db, store, run, group)
    detail = f"{counts['created']} notes, {counts['rejected']} files rejected"
    record_activity(db, None, INTAKE_DONE, practice_id=practice.id, detail=detail)
    await db.commit()
    return counts["created"]


async def _ingest(db: AsyncSession, store: ListingStore, run: IntakeRun, group: InboxGroup) -> Counter[str]:
    counts: Counter[str] = Counter()
    opened: OpenBatches = {}
    for keys in intake_batches(group.keys):
        ready: list[tuple[str, UploadFile]] = []
        for key in keys:
            sent = UploadFile(PurePosixPath(key).name, await store.get(key), None, None)
            file, problem = await readable_upload(sent)
            if problem is None and await _waits(db, run, file):
                counts += await _hold(db, store, run, key, file)
                continue
            if problem is None:
                ready.append((key, await _with_read_fields(db, run, file)))
                continue
            await _reject(store, run.stamp, key, sent.data, problem)
            counts["rejected"] += 1
        if ready:
            counts += await _upload_group(db, store, run, group, ready, opened=opened)
    return counts


async def _waits(db: AsyncSession, run: IntakeRun, file: UploadFile) -> bool:
    if not run.checked:
        return False
    digest, texts = file_digest(file), await page_texts(file.data)
    if await settled_digests(db, run.practice.id, {digest}):
        return False
    return waits_for_a_person(await stored_answer(db, run.practice.id, digest), texts)


async def _hold(db: AsyncSession, store: ListingStore, run: IntakeRun, key: str, file: UploadFile) -> Counter[str]:
    word = file.original is not None
    arrival = Arrival(run.practice, FOLDER_CHANNEL, file.name, file.data, INTAKE_ACTOR, word=word)
    try:
        await hold_arrival(db, store, arrival)
    except Invalid as error:
        await db.rollback()
        await _reject(store, run.stamp, key, file.as_sent, error.message)
        return Counter(rejected=1)
    await db.commit()
    await _keep(store, run.stamp, key, file.as_sent)
    return Counter(held=1)


async def _upload_group(
    db: AsyncSession,
    store: ListingStore,
    run: IntakeRun,
    group: InboxGroup,
    ready: list[tuple[str, UploadFile]],
    *,
    opened: OpenBatches,
) -> Counter[str]:
    plan = UploadPlan(group.provider_id, group.service_date, run.config.place_code or "", run.config.visit_type)
    try:
        result = await create_intake_upload(db, store, run.practice, plan, [file for _, file in ready], opened=opened)
    except Unavailable:
        raise
    except AppError as error:
        for key, file in ready:
            await _reject(store, run.stamp, key, file.as_sent, error.message)
        return Counter(rejected=len(ready))
    duplicates = set(result.duplicates)
    for key, file in ready:
        if file.name in duplicates:
            await _reject(store, run.stamp, key, file.as_sent, ALREADY_UPLOADED)
        else:
            await _keep(store, run.stamp, key, file.as_sent)
    return Counter(created=len(result.accepted), rejected=len(duplicates))


async def _with_read_fields(db: AsyncSession, run: IntakeRun, file: UploadFile) -> UploadFile:
    answer = await stored_answer(db, run.practice.id, file_digest(file))
    return replace(file, payer=confident_payer(payer_of(answer, run.payers)), billed=named_codes_text(answer))


def _target(stamp: Stamp, folder: str, key: str, data: bytes) -> str:
    suffix = PurePosixPath(key).suffix.lower()
    kept = suffix if KEPT_SUFFIX.fullmatch(suffix) else ""
    return f"{stamp.inbox}{folder}/{stamp.day.isoformat()}/{hashlib.sha256(data).hexdigest()}{kept}"


async def _keep(store: ListingStore, stamp: Stamp, key: str, data: bytes) -> None:
    await move_out_of_inbox(store, stamp.inbox, key, _target(stamp, PROCESSED, key, data), data)


async def _reject(store: ListingStore, stamp: Stamp, key: str, data: bytes, reason: str) -> None:
    target = _target(stamp, REJECTED, key, data)
    note = f"file: {key[len(stamp.inbox) :]}\nreason: {reason}\nat: {stamp.at.isoformat()}\n"
    await store.put(f"{target}.reason.txt", note.encode("utf-8"), content_type=REASON_TYPE)
    await move_out_of_inbox(store, stamp.inbox, key, target, data)
