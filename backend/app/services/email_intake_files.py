from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.mail_message import Attachment
from app.adapters.object_store import ObjectStore
from app.adapters.ocr import PageReader
from app.codes.service_dates import service_date_gap
from app.core.config import BACKGROUND_MODEL_SECONDS
from app.core.deadlines import Deadline
from app.core.errors import AppError, Invalid, Unavailable
from app.models import Note, Practice
from app.models.upload_runs import EMAIL_CHANNEL
from app.services.file_reads import ANSWERED, FieldReader, FileToRead, ReadOutcome, read_files
from app.services.intake import ALREADY_UPLOADED
from app.services.intake_inbox import arrival_name
from app.services.intake_settings import IntakeConfig, intake_config
from app.services.note_files import ONLY_NOTE_FILES, page_texts
from app.services.payer_matching import PayerRef, confident_payer, payer_of, payer_refs
from app.services.practice_directory import active_places, active_providers, field_lists
from app.services.quoted_names import only_named
from app.services.scanned_text import PageScanner, page_scanner, with_scanned_text
from app.services.several_notes import waits_for_a_person
from app.services.source_files import Arrival, hold_arrival
from app.services.upload_matching import CHECK_BELOW, FileMatch, ProviderRef, match_file, named_codes_text
from app.services.uploads import (
    INTAKE_ACTOR,
    PlannedBatch,
    UploadFile,
    UploadPlan,
    file_digest,
    file_problem,
    received_file,
    stage_intake_upload,
)

__all__ = [
    "ACCEPTED",
    "HELD",
    "NO_PLACE",
    "NO_PROVIDER",
    "NO_SERVICE_DATE",
    "REFUSED",
    "UNREAD_REASON",
    "Delivered",
    "FileOutcome",
    "deliver_attachments",
    "plan_for",
]

ACCEPTED = "accepted"
HELD = "held"
REFUSED = "refused"
NO_PROVIDER = "the file does not name an active provider clearly enough"
NO_SERVICE_DATE = "the file does not show the date of service clearly enough"
NO_PLACE = "the file shows no place of service and intake has none set"
UNREAD_REASON = "Bodha could not read the file; send it again later"
UNNAMED = "attachment.pdf"


@dataclass(frozen=True)
class FileOutcome:
    sha256: str
    size: int
    outcome: str
    reason: str | None = None
    note_id: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "sha256": self.sha256,
            "bytes": self.size,
            "outcome": self.outcome,
            "reason": self.reason,
            "note_id": self.note_id,
        }


@dataclass(frozen=True)
class Delivered:
    files: list[FileOutcome]
    read_later: int = 0


@dataclass(frozen=True)
class ReceivedFile:
    name: str
    file: UploadFile
    pages: tuple[str, ...]
    reason: str | None


@dataclass(frozen=True)
class PlacedFile:
    file: UploadFile
    plan: UploadPlan | None
    reason: str | None
    several: bool = False


@dataclass(frozen=True)
class Directory:
    providers: Sequence[ProviderRef]
    places: Mapping[str, str]
    config: IntakeConfig
    today: date
    payers: Sequence[PayerRef]
    checked: bool = True


async def deliver_attachments(
    db: AsyncSession,
    store: ObjectStore,
    practice: Practice,
    attachments: Sequence[Attachment],
    *,
    today: date,
    reader: PageReader | None = None,
    fields: FieldReader | None = None,
    last_try: bool = True,
) -> Delivered:
    providers, places, payers = await active_providers(db, practice.id), await active_places(db), payer_refs(practice)
    directory = Directory(providers, places, intake_config(practice), today, payers, fields is not None)
    scanner = page_scanner(reader)
    received = [await _received(attachment, scanner) for attachment in attachments]
    readable = [item for item in received if item.reason is None]
    sent = [FileToRead(item.name, file_digest(item.file), item.pages) for item in readable]
    lists = field_lists(providers, places, payers)
    read = await read_files(db, fields, practice.id, sent, lists, deadline=Deadline.after(BACKGROUND_MODEL_SECONDS))
    unread = sum(not outcome.settled for outcome in read)
    if unread and fields is not None and not last_try:
        return Delivered([], unread)
    outcomes = iter(read)
    placed = [_placed(item, next(outcomes) if item.reason is None else None, directory) for item in received]
    held = [await _held(db, store, practice, item) for item in placed if item.several]
    outcomes_by_file = iter(await _stage(db, store, practice, [item for item in placed if not item.several]))
    return Delivered([held.pop(0) if item.several else next(outcomes_by_file) for item in placed])


async def _held(db: AsyncSession, store: ObjectStore, practice: Practice, item: PlacedFile) -> FileOutcome:
    file, sent = item.file, item.file.as_sent
    digest = hashlib.sha256(sent).hexdigest()
    arrival = Arrival(practice, EMAIL_CHANNEL, file.name, file.data, INTAKE_ACTOR, word=file.original is not None)
    try:
        source = await hold_arrival(db, store, arrival)
    except Invalid as error:
        return FileOutcome(digest, len(sent), REFUSED, error.message)
    if source.state == "split":
        return FileOutcome(digest, len(sent), REFUSED, ALREADY_UPLOADED)
    return FileOutcome(digest, len(sent), HELD)


async def _stage(
    db: AsyncSession, store: ObjectStore, practice: Practice, placed: Sequence[PlacedFile]
) -> list[FileOutcome]:
    ready = [item for item in placed if item.plan is not None]
    if not ready:
        return [_outcome(item, None, {}) for item in placed]
    try:
        async with db.begin_nested():
            result = await stage_intake_upload(db, store, practice, _batches(ready))
    except Unavailable:
        raise
    except AppError as error:
        return [_outcome(item, error.message if item.plan else None, {}) for item in placed]
    notes = await _note_ids(db, practice.id, result.batch_ids)
    unclaimed = Counter(result.accepted)
    outcomes: list[FileOutcome] = []
    for item in placed:
        accepted = item.plan is not None and unclaimed[item.file.name] > 0
        unclaimed[item.file.name] -= accepted
        outcomes.append(_outcome(item, None if accepted or item.plan is None else ALREADY_UPLOADED, notes))
    return outcomes


def plan_for(match: FileMatch, config: IntakeConfig) -> tuple[UploadPlan | None, str | None]:
    if match.provider.value is None or match.provider.confidence < CHECK_BELOW:
        return None, NO_PROVIDER
    if match.service_date.value is None or match.service_date.confidence < CHECK_BELOW:
        return None, NO_SERVICE_DATE
    if gap := service_date_gap(match.service_date.value):
        return None, gap
    checked = match.place.value if match.place.confidence >= CHECK_BELOW else None
    place = checked or config.place_code
    if not place:
        return None, NO_PLACE
    return UploadPlan(match.provider.value, match.service_date.value, place, config.visit_type), None


async def _received(attachment: Attachment, scanner: PageScanner | None) -> ReceivedFile:
    name = attachment.name or UNNAMED
    sent = UploadFile(arrival_name(name, attachment.data), attachment.data, None, None)
    if not attachment.is_note:
        return ReceivedFile(name, sent, (), ONLY_NOTE_FILES)
    try:
        file = await received_file(sent)
    except Invalid as error:
        return ReceivedFile(name, sent, (), error.message)
    problem = file_problem(file)
    if problem is not None:
        return ReceivedFile(name, file, (), problem)
    pages = await with_scanned_text(file.data, await page_texts(file.data), scanner)
    return ReceivedFile(name, file, tuple(pages), None)


def _placed(item: ReceivedFile, read: ReadOutcome | None, directory: Directory) -> PlacedFile:
    if item.reason is not None:
        return PlacedFile(item.file, None, item.reason)
    if read is None or read.state != ANSWERED:
        waits = directory.checked and waits_for_a_person(None, item.pages)
        return PlacedFile(item.file, None, None if waits else UNREAD_REASON, several=waits)
    answer = only_named(read.answer, directory.providers, directory.places, directory.payers)
    if waits_for_a_person(answer, item.pages):
        return PlacedFile(item.file, None, None, several=True)
    match = match_file(answer, directory.providers, directory.places, today=directory.today)
    plan, reason = plan_for(match, directory.config)
    payer = confident_payer(payer_of(answer, directory.payers))
    return PlacedFile(replace(item.file, payer=payer, billed=named_codes_text(answer)), plan, reason)


def _batches(ready: Sequence[PlacedFile]) -> list[PlannedBatch]:
    grouped: dict[UploadPlan, list[UploadFile]] = {}
    for item in ready:
        if item.plan is not None:
            grouped.setdefault(item.plan, []).append(item.file)
    return list(grouped.items())


async def _note_ids(db: AsyncSession, practice_id: str, batch_ids: Sequence[str]) -> dict[str, str]:
    rows = await db.execute(
        select(Note.file_sha256, Note.id).where(Note.practice_id == practice_id, Note.batch_id.in_(batch_ids))
    )
    return dict(rows.tuples().all())


def _outcome(item: PlacedFile, refusal: str | None, notes: Mapping[str, str]) -> FileOutcome:
    sent = item.file.as_sent
    sha256 = hashlib.sha256(sent).hexdigest()
    reason = refusal or item.reason
    if reason is not None:
        return FileOutcome(sha256, len(sent), REFUSED, reason)
    stored = hashlib.sha256(item.file.data).hexdigest()
    if stored not in notes:
        raise RuntimeError("an accepted intake attachment has no note in its batch")
    return FileOutcome(sha256, len(sent), ACCEPTED, None, notes[stored])
