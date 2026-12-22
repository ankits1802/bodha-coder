from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.ocr import PageReader
from app.ai.file_fields import FileFieldsAnswer
from app.codes.service_dates import service_date_gap
from app.core.calendar import today_in
from app.core.config import UPLOAD_REQUEST_FILES, get_settings
from app.core.deadlines import Deadline
from app.core.deps import Actor
from app.core.errors import Invalid
from app.core.plurals import counted
from app.core.roles import NOTE_READERS
from app.services.audit_log import record_access
from app.services.file_reads import FieldReader, FileToRead, read_files
from app.services.held_files import held_digests
from app.services.note_files import REQUEST_READING_SECONDS, read_note_file, readable_page_texts
from app.services.payer_matching import PayerRef, confident_payer, payer_of, payer_refs
from app.services.practice_directory import active_places, active_providers, field_lists
from app.services.same_visits import SameVisit, Visit, same_day_notes
from app.services.scanned_text import page_scanner, with_scanned_text
from app.services.several_notes import needs_split, settled_digests
from app.services.trial_limits import ensure_trial_room
from app.services.upload_matching import (
    FileMatch,
    Matched,
    ProviderRef,
    match_file,
    named_codes_text,
    note_visit_code,
    seen_patient,
)

__all__ = ["PreviewFile", "Readers", "preview_files"]

PREVIEWED = "previewed uploads"


@dataclass(frozen=True)
class PreviewFile:
    name: str
    data: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass(frozen=True)
class FileRead:
    answer: FileFieldsAnswer | None
    texts: tuple[str, ...]


@dataclass(frozen=True)
class PageOne:
    file: PreviewFile
    answer: FileFieldsAnswer | None
    match: FileMatch
    visit: Visit
    needs_split: bool


@dataclass(frozen=True)
class Directory:
    providers: list[ProviderRef]
    places: dict[str, str]
    payers: list[PayerRef]
    today: date
    project_id: str | None = None


@dataclass(frozen=True)
class Readers:
    deadline: Deadline
    pages: PageReader | None = None
    fields: FieldReader | None = None


async def preview_files(
    db: AsyncSession, actor: Actor, sent: list[PreviewFile], readers: Readers, *, project_id: str | None = None
) -> list[dict[str, Any]]:
    if not sent:
        raise Invalid("add at least one note")
    if len(sent) > UPLOAD_REQUEST_FILES:
        raise Invalid(f"add at most {UPLOAD_REQUEST_FILES} notes at a time")
    await ensure_trial_room(db, actor.own_practice, len(sent))
    until = Deadline.after(REQUEST_READING_SECONDS)
    files = [replace(file, data=(await read_note_file(file.name, file.data, until=until)).pdf) for file in sent]
    directory = Directory(
        await active_providers(db, actor.practice_id),
        await active_places(db),
        payer_refs(actor.own_practice),
        today_in(actor.zone),
        project_id,
    )
    held = await held_digests(db, actor.practice_id, [file.sha256 for file in files], project_id=project_id)
    await db.commit()
    texts = [await readable_page_texts(file.name, file.data, until=until) for file in files]
    read = await _read(db, files, texts, directory, readers, practice_id=actor.practice_id)
    settled = await settled_digests(db, actor.practice_id, [file.sha256 for file in files])
    pages = [_placement(file, item, directory, settled) for file, item in zip(files, read, strict=True)]
    seen = await same_day_notes(db, actor.practice_id, [page.visit for page in pages])
    shown = _named_visits if actor.role in NOTE_READERS else _visit_flag
    previews = [
        _view(page, duplicate=page.file.sha256 in held, same_visits=shown(page, found))
        | _payer_view(payer_of(page.answer, directory.payers))
        for page, found in zip(pages, seen, strict=True)
    ]
    record_access(db, actor, PREVIEWED, detail=counted(len(files), "file"))
    await db.commit()
    return previews


async def _read(
    db: AsyncSession,
    files: Sequence[PreviewFile],
    texts: Sequence[tuple[str, ...]],
    directory: Directory,
    readers: Readers,
    *,
    practice_id: str,
) -> list[FileRead]:
    scanning = readers.deadline.sooner_by(get_settings().file_read_timeout_seconds)
    scanner = page_scanner(readers.pages, deadline=scanning)
    pages = await asyncio.gather(
        *(with_scanned_text(file.data, text, scanner) for file, text in zip(files, texts, strict=True))
    )
    sent = [FileToRead(file.name, file.sha256, read) for file, read in zip(files, pages, strict=True)]
    lists = field_lists(directory.providers, directory.places, directory.payers)
    read = await read_files(db, readers.fields, practice_id, sent, lists, deadline=readers.deadline)
    return [FileRead(outcome.answer, texts) for outcome, texts in zip(read, pages, strict=True)]


def _placement(file: PreviewFile, read: FileRead, directory: Directory, settled: Collection[str]) -> PageOne:
    answer = read.answer
    match = match_file(answer, directory.providers, directory.places, today=directory.today)
    seen = seen_patient(answer, on=directory.today)
    visit = Visit(match.provider.value, match.service_date.value, seen.name, seen.birth_date, directory.project_id)
    several = file.sha256 not in settled and needs_split(answer, read.texts)
    return PageOne(file, answer, match, visit, several)


def _view(page: PageOne, *, duplicate: bool, same_visits: list[dict[str, str | None]]) -> dict[str, Any]:
    match = page.match
    stated = note_visit_code(page.answer)
    return {
        "file_name": page.file.name,
        "cpt": named_codes_text(page.answer),
        "note_code": stated.as_text() if stated else None,
        "duplicate": duplicate,
        "same_visits": same_visits,
        "provider_id": match.provider.value,
        "service_date": match.service_date.value.isoformat() if match.service_date.value else None,
        "code_set_gap": service_date_gap(match.service_date.value) if match.service_date.value else None,
        "place_code": match.place.value,
        "patient_name": match.patient.value,
        "confidence": {
            "provider": match.provider.confidence,
            "service_date": match.service_date.confidence,
            "place": match.place.confidence,
            "patient": match.patient.confidence,
        },
        "overall": match.confidence,
        "to_check": match.to_check,
        "place_read": match.place_read,
        "needs_split": page.needs_split,
    }


def _named_visits(page: PageOne, found: list[SameVisit]) -> list[dict[str, str | None]]:
    return [
        {
            "note_id": row.id,
            "provider_id": row.provider_id,
            "service_date": row.service_date.isoformat(),
            "file_name": row.file_name,
        }
        for row in found
    ]


def _visit_flag(page: PageOne, found: list[SameVisit]) -> list[dict[str, str | None]]:
    visit = page.visit
    if visit.service_date is None or not any(row.provider_id == visit.provider_id for row in found):
        return []
    return [
        {
            "note_id": None,
            "provider_id": visit.provider_id,
            "service_date": visit.service_date.isoformat(),
            "file_name": None,
        }
    ]


def _payer_view(payer: Matched[str]) -> dict[str, Any]:
    return {
        "payer_id": payer.value,
        "payer_confidence": payer.confidence,
        "payer_confident": bool(confident_payer(payer)),
    }
