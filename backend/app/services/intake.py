from __future__ import annotations

import asyncio
import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_listing import ListingStore
from app.codes.billing_codes import parse_note_filename
from app.codes.service_dates import service_date_gap
from app.core.calendar import zone_named
from app.core.db import exclusive_job
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.errors import AppError, Invalid
from app.models import Practice
from app.services.audit_log import record_activity
from app.services.intake_settings import PROCESSED, REJECTED, IntakeConfig, inbox_prefix, intake_config
from app.services.note_files import (
    DOCX_SUFFIX,
    DOCX_TYPE,
    NOTE_SUFFIXES,
    ONLY_NOTE_FILES,
    PDF_SUFFIX,
    PDF_TYPE,
    page_texts,
)
from app.services.payer_matching import PayerRef, confident_payer, payer_in, payer_refs
from app.services.uploads import UploadFile, UploadPlan, create_intake_upload, file_problem, received_file

__all__ = ["ALREADY_UPLOADED", "InboxGroup", "InboxSort", "accepts_intake", "arrival_name", "poll_intake", "sort_inbox"]

INTAKE_DONE = "intake processed"
OTHER_TYPE = "application/octet-stream"
REASON_TYPE = "text/plain; charset=utf-8"
DAY_FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEPT_SUFFIX = re.compile(r"^\.[a-z0-9]{1,8}$")
ARRIVAL_NAME = re.compile(r"^[0-9a-f]{64}( - [0-9A-Z]{5})?(\.[a-z0-9]{1,8})?$")
LAYOUT = "files go in <provider folder>/<YYYY-MM-DD>/<file>.pdf or .docx"
ALREADY_UPLOADED = "this note was already uploaded"
STORED_TYPES = {PDF_SUFFIX: PDF_TYPE, DOCX_SUFFIX: DOCX_TYPE}


@dataclass(frozen=True)
class InboxGroup:
    folder: str
    provider_id: str
    service_date: date
    keys: tuple[str, ...]


@dataclass(frozen=True)
class InboxSort:
    groups: tuple[InboxGroup, ...]
    rejects: tuple[tuple[str, str], ...]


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


async def poll_intake(db: AsyncSession, store: ListingStore, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    created = 0
    for practice in await _intake_practices(db, now):
        created += await _locked_poll(db, store, practice, now)
    return created


def arrival_name(name: str, data: bytes) -> str:
    suffix = PurePosixPath(name).suffix.lower()
    kept = suffix if KEPT_SUFFIX.fullmatch(suffix) else ""
    cpt = parse_note_filename(name).cpt if kept in NOTE_SUFFIXES else None
    coded = f" - {cpt}" if cpt else ""
    return f"{hashlib.sha256(data).hexdigest()}{coded}{kept}"


def sort_inbox(inbox: str, keys: Sequence[str], config: IntakeConfig, today: date) -> InboxSort:
    grouped: dict[tuple[str, date], list[str]] = {}
    rejects: list[tuple[str, str]] = []
    for key in keys:
        relative = _relative(inbox, key)
        if relative is None:
            continue
        parts = relative.split("/")
        problem = _placement_problem(parts, config, today)
        if problem is not None:
            rejects.append((key, problem))
            continue
        grouped.setdefault((parts[0], date.fromisoformat(parts[1])), []).append(key)
    groups = tuple(
        InboxGroup(folder, config.provider_by_folder[folder], day, tuple(sorted(found)))
        for (folder, day), found in sorted(grouped.items())
    )
    return InboxSort(groups, tuple(rejects))


def _relative(inbox: str, key: str) -> str | None:
    relative = key[len(inbox) :] if key.startswith(inbox) else ""
    if not relative or relative.endswith("/") or relative.split("/")[0] in (PROCESSED, REJECTED):
        return None
    return relative


def _placement_problem(parts: list[str], config: IntakeConfig, today: date) -> str | None:
    if len(parts) != 3 or not all(parts):
        return LAYOUT
    folder, day_text, name = parts
    if folder not in config.provider_by_folder:
        return f"no provider is set for the folder {folder}"
    day = _day(day_text)
    if day is None:
        return f"{day_text} is not a date (YYYY-MM-DD)"
    if day > today:
        return f"the date of service {day_text} is in the future"
    if gap := service_date_gap(day):
        return gap
    if not name.lower().endswith(NOTE_SUFFIXES):
        return ONLY_NOTE_FILES
    return None


def _day(text: str) -> date | None:
    if DAY_FOLDER.fullmatch(text) is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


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


async def _locked_poll(db: AsyncSession, store: ListingStore, practice: Practice, now: datetime) -> int:
    async with exclusive_job(db, f"intake:{practice.id}") as held:
        if not held:
            return 0
        return await _poll_practice(db, store, practice, now)


async def _poll_practice(db: AsyncSession, store: ListingStore, practice: Practice, now: datetime) -> int:
    config = intake_config(practice)
    inbox = inbox_prefix(practice.id, config)
    stamp = Stamp(inbox, now, now.astimezone(zone_named(practice.time_zone)).date())
    arrived = await _rename_arrivals(store, inbox, await store.list_keys(inbox))
    found = sort_inbox(inbox, arrived, config, stamp.day)
    if not found.groups and not found.rejects:
        return 0
    counts: Counter[str] = Counter(rejected=len(found.rejects))
    for key, reason in found.rejects:
        await _reject(store, stamp, key, await store.get(key), reason)
    run = IntakeRun(practice, config, stamp, payer_refs(practice))
    for group in found.groups:
        counts += await _ingest(db, store, run, group)
    detail = f"{counts['created']} notes, {counts['rejected']} files rejected"
    record_activity(db, None, INTAKE_DONE, practice_id=practice.id, detail=detail)
    await db.commit()
    return counts["created"]


async def _rename_arrivals(store: ListingStore, inbox: str, keys: Sequence[str]) -> list[str]:
    arrived: set[str] = set()
    for key in keys:
        if _relative(inbox, key) is None:
            continue
        path = PurePosixPath(key)
        if ARRIVAL_NAME.fullmatch(path.name):
            arrived.add(key)
            continue
        data = await store.get(key)
        target = f"{path.parent}/{arrival_name(path.name, data)}"
        await _move(store, inbox, key, target, data)
        arrived.add(target)
    return sorted(arrived)


async def _ingest(db: AsyncSession, store: ListingStore, run: IntakeRun, group: InboxGroup) -> Counter[str]:
    ready: list[tuple[str, UploadFile]] = []
    counts: Counter[str] = Counter()
    for key in group.keys:
        sent = UploadFile(PurePosixPath(key).name, await store.get(key), None, None)
        file, problem = await _readable(sent)
        if problem is None:
            ready.append((key, await _with_document_payer(file, run.payers)))
            continue
        await _reject(store, run.stamp, key, sent.data, problem)
        counts["rejected"] += 1
    if ready:
        counts += await _upload_group(db, store, run, group, ready)
    return counts


async def _upload_group(
    db: AsyncSession, store: ListingStore, run: IntakeRun, group: InboxGroup, ready: list[tuple[str, UploadFile]]
) -> Counter[str]:
    plan = UploadPlan(group.provider_id, group.service_date, run.config.place_code or "", run.config.visit_type)
    try:
        result = await create_intake_upload(db, store, run.practice, plan, [file for _, file in ready])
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


async def _readable(sent: UploadFile) -> tuple[UploadFile, str | None]:
    try:
        file = await received_file(sent)
    except Invalid as error:
        return sent, error.message
    return file, file_problem(file)


async def _with_document_payer(file: UploadFile, payers: Sequence[PayerRef]) -> UploadFile:
    text = "\n".join(await asyncio.to_thread(page_texts, file.data))
    return replace(file, payer=confident_payer(payer_in(text, payers)))


def _content_type(key: str) -> str:
    return STORED_TYPES.get(PurePosixPath(key).suffix.lower(), OTHER_TYPE)


def _target(stamp: Stamp, folder: str, key: str, data: bytes) -> str:
    suffix = PurePosixPath(key).suffix.lower()
    kept = suffix if KEPT_SUFFIX.fullmatch(suffix) else ""
    return f"{stamp.inbox}{folder}/{stamp.day.isoformat()}/{hashlib.sha256(data).hexdigest()}{kept}"


async def _keep(store: ListingStore, stamp: Stamp, key: str, data: bytes) -> None:
    await _move(store, stamp.inbox, key, _target(stamp, PROCESSED, key, data), data)


async def _reject(store: ListingStore, stamp: Stamp, key: str, data: bytes, reason: str) -> None:
    target = _target(stamp, REJECTED, key, data)
    note = f"file: {key[len(stamp.inbox) :]}\nreason: {reason}\nat: {stamp.at.isoformat()}\n"
    await store.put(f"{target}.reason.txt", note.encode("utf-8"), content_type=REASON_TYPE)
    await _move(store, stamp.inbox, key, target, data)


async def _move(store: ListingStore, inbox: str, key: str, target: str, data: bytes) -> None:
    if _relative(inbox, key) is None or target == key:
        raise ValueError("intake moves only new arrivals out of the inbox")
    await store.put(target, data, content_type=_content_type(target))
    if hashlib.sha256(await store.get(target)).digest() != hashlib.sha256(data).digest():
        raise OSError("the kept copy of an intake file differs from the arrival; the arrival stays in the inbox")
    await store.delete([key])
