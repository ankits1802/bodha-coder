from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath

from app.adapters.object_listing import ListingStore
from app.codes.service_dates import service_date_gap
from app.services.intake_settings import PROCESSED, REJECTED, IntakeConfig
from app.services.note_files import DOCX_SUFFIX, DOCX_TYPE, NOTE_SUFFIXES, ONLY_NOTE_FILES, PDF_SUFFIX, PDF_TYPE

__all__ = [
    "KEPT_SUFFIX",
    "InboxGroup",
    "InboxSort",
    "arrival_keys",
    "arrival_name",
    "inbox_relative",
    "is_arrival_name",
    "move_out_of_inbox",
    "sort_inbox",
]

OTHER_TYPE = "application/octet-stream"
DAY_FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEPT_SUFFIX = re.compile(r"^\.[a-z0-9]{1,8}$")
ARRIVAL_NAME = re.compile(r"^[0-9a-f]{64}( - [0-9A-Z]{5})?(\.[a-z0-9]{1,8})?$")
LAYOUT = "files go in <provider folder>/<YYYY-MM-DD>/<file>.pdf or .docx"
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


def arrival_name(name: str, data: bytes) -> str:
    suffix = PurePosixPath(name).suffix.lower()
    kept = suffix if KEPT_SUFFIX.fullmatch(suffix) else ""
    return f"{hashlib.sha256(data).hexdigest()}{kept}"


def is_arrival_name(key: str) -> bool:
    return ARRIVAL_NAME.fullmatch(PurePosixPath(key).name) is not None


def sort_inbox(inbox: str, keys: Sequence[str], config: IntakeConfig, today: date) -> InboxSort:
    grouped: dict[tuple[str, date], list[str]] = {}
    rejects: list[tuple[str, str]] = []
    for key in keys:
        relative = inbox_relative(inbox, key)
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


async def arrival_keys(store: ListingStore, inbox: str) -> list[str]:
    level = await store.list_level(inbox)
    keys = list(level.keys)
    for folder in level.folders:
        if folder[len(inbox) :].rstrip("/") not in (PROCESSED, REJECTED):
            keys += await store.list_keys(folder)
    return sorted(key for key in keys if inbox_relative(inbox, key) is not None)


def inbox_relative(inbox: str, key: str) -> str | None:
    relative = key[len(inbox) :] if key.startswith(inbox) else ""
    if not relative or relative.endswith("/") or relative.split("/")[0] in (PROCESSED, REJECTED):
        return None
    return relative


async def move_out_of_inbox(store: ListingStore, inbox: str, key: str, target: str, data: bytes) -> None:
    if inbox_relative(inbox, key) is None or target == key:
        raise ValueError("intake moves only new arrivals out of the inbox")
    await store.put(target, data, content_type=STORED_TYPES.get(PurePosixPath(target).suffix.lower(), OTHER_TYPE))
    if hashlib.sha256(await store.get(target)).digest() != hashlib.sha256(data).digest():
        raise OSError("the kept copy of an intake file differs from the arrival; the arrival stays in the inbox")
    await store.delete([key])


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
