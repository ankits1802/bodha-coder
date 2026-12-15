from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.ocr import PageReader
from app.codes.billing_codes import FilenameFacts, parse_note_filename
from app.codes.note_codes import visit_code_in_note
from app.codes.service_dates import service_date_gap
from app.core.calendar import today_in
from app.core.config import UPLOAD_REQUEST_FILES
from app.core.deps import Actor
from app.core.errors import Invalid
from app.core.plurals import counted
from app.core.roles import NOTE_READERS
from app.models import PlaceOfService, Provider
from app.services.audit_log import record_access
from app.services.held_files import held_digests
from app.services.note_files import read_note_file, readable_page_texts
from app.services.payer_matching import PayerRef, confident_payer, payer_in, payer_refs
from app.services.same_visits import SameVisit, Visit, same_day_notes
from app.services.scanned_text import PageScanner, page_scanner, with_scanned_text
from app.services.upload_matching import FileMatch, Matched, ProviderRef, conventional_patient, match_file, seen_patient

__all__ = ["PreviewFile", "active_places", "active_providers", "preview_files"]

PREVIEWED = "previewed uploads"


@dataclass(frozen=True)
class PreviewFile:
    name: str
    data: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass(frozen=True)
class PageOne:
    file: PreviewFile
    facts: FilenameFacts
    text: str
    match: FileMatch
    visit: Visit


@dataclass(frozen=True)
class Directory:
    providers: list[ProviderRef]
    places: dict[str, str]
    payers: list[PayerRef]
    today: date
    project_id: str | None = None


async def preview_files(
    db: AsyncSession,
    actor: Actor,
    sent: list[PreviewFile],
    *,
    reader: PageReader | None = None,
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    if not sent:
        raise Invalid("add at least one note")
    if len(sent) > UPLOAD_REQUEST_FILES:
        raise Invalid(f"add at most {UPLOAD_REQUEST_FILES} notes at a time")
    files = [replace(file, data=(await read_note_file(file.name, file.data)).pdf) for file in sent]
    directory = Directory(
        await active_providers(db, actor.practice_id),
        await active_places(db),
        payer_refs(actor.own_practice),
        today_in(actor.zone),
        project_id,
    )
    held = await held_digests(db, actor.practice_id, [file.sha256 for file in files], project_id=project_id)
    texts = [await asyncio.to_thread(readable_page_texts, file.name, file.data) for file in files]
    scanner = page_scanner(reader)
    pages = await asyncio.gather(
        *(_placement(file, text, directory, scanner) for file, text in zip(files, texts, strict=True))
    )
    seen = await same_day_notes(db, actor.practice_id, [page.visit for page in pages])
    shown = _named_visits if actor.role in NOTE_READERS else _visit_flag
    previews = [
        _view(page, duplicate=page.file.sha256 in held, same_visits=shown(page, found))
        | _payer_view(payer_in(page.text, directory.payers))
        for page, found in zip(pages, seen, strict=True)
    ]
    record_access(db, actor, PREVIEWED, detail=counted(len(files), "file"))
    await db.commit()
    return previews


async def active_places(db: AsyncSession) -> dict[str, str]:
    rows = await db.execute(select(PlaceOfService.code, PlaceOfService.name).where(PlaceOfService.active))
    return dict(rows.tuples().all())


async def active_providers(db: AsyncSession, practice_id: str) -> list[ProviderRef]:
    rows = await db.execute(
        select(Provider.id, Provider.name, Provider.npi, Provider.place_code)
        .where(Provider.practice_id == practice_id, Provider.active)
        .order_by(Provider.name, Provider.id)
    )
    return [ProviderRef(*row) for row in rows.tuples()]


async def _placement(
    file: PreviewFile, texts: tuple[str, ...], directory: Directory, scanner: PageScanner | None
) -> PageOne:
    facts = parse_note_filename(file.name)
    pages = await with_scanned_text(file.data, texts, scanner)
    text = "\n".join(pages)
    match = match_file(pages, facts, directory.providers, directory.places, today=directory.today)
    patient = seen_patient(text, conventional_patient(facts, [item.name for item in directory.providers]))
    visit = Visit(
        match.provider.value, match.service_date.value, patient.name, patient.birth_date, directory.project_id
    )
    return PageOne(file, facts, text, match, visit)


def _view(page: PageOne, *, duplicate: bool, same_visits: list[dict[str, str | None]]) -> dict[str, Any]:
    match = page.match
    return {
        "file_name": page.file.name,
        "cpt": page.facts.cpt,
        "note_code": _note_code(page.text),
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
    }


def _note_code(text: str) -> str | None:
    code = visit_code_in_note(text)
    return code.as_text() if code else None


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
