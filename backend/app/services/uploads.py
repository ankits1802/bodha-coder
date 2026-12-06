from __future__ import annotations

import hashlib
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, note_document_key, word_original_key
from app.codes.billing_codes import Code, parse_code_list, parse_note_filename
from app.codes.places import setting_for
from app.core.calendar import day_bounds, zone_named
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import Invalid, NotFound
from app.models import VOIDED, Batch, CodeSet, Note, PlaceOfService, Practice, Provider, new_id
from app.services.analysis import request_analysis
from app.services.audit_log import SystemActor, record_access, record_system_access
from app.services.note_files import DOCX_TYPE, PDF_TYPE, check_pdf, read_note_file
from app.services.payers import INACTIVE_PAYER, is_active_payer

UPLOADED_NOTES = "uploaded notes"
UPLOAD_SOURCE = "upload"
INTAKE_SOURCE = "intake"
FHIR_SOURCE = "fhir"
INTAKE_ACTOR = SystemActor("bodha-intake", "Bodha intake")
FHIR_ACTOR = SystemActor("bodha-ehr", "Bodha EHR connection")
SYSTEM_ACTORS = {INTAKE_SOURCE: INTAKE_ACTOR, FHIR_SOURCE: FHIR_ACTOR}
NO_PAYER = ""


@dataclass(frozen=True)
class UploadFile:
    name: str
    data: bytes
    billed: str | None
    visit_type: str | None
    payer: str | None = None
    original: bytes | None = None

    @property
    def as_sent(self) -> bytes:
        return self.data if self.original is None else self.original


@dataclass(frozen=True)
class UploadPlan:
    provider_id: str
    service_date: date
    place_code: str
    visit_type: str


@dataclass(frozen=True)
class FilePlacement:
    provider_id: str | None = None
    service_date: date | None = None
    place_code: str | None = None


@dataclass(frozen=True)
class UploadResult:
    batch_ids: list[str]
    accepted: list[str]
    duplicates: list[str]
    sent_before: list[str] = field(default_factory=list)

    @property
    def batch_id(self) -> str | None:
        return self.batch_ids[0] if self.batch_ids else None

    @property
    def sent(self) -> list[str]:
        return [*self.accepted, *self.sent_before]

    def detail(self) -> str:
        if len(self.batch_ids) == 1:
            return f"{len(self.accepted)} notes, batch {self.batch_id}"
        return f"{len(self.accepted)} notes in {len(self.batch_ids)} batches"


@dataclass(frozen=True)
class Uploader:
    practice_id: str
    zone: ZoneInfo
    user_id: str | None
    source: str
    run: str | None = None


PlannedBatch = tuple[UploadPlan, list[UploadFile]]
OpenBatches = dict[UploadPlan, str]


@dataclass(frozen=True)
class RunSoFar:
    opened: OpenBatches
    stored: frozenset[str] = frozenset()


def grouped_files(
    files: list[tuple[UploadFile, FilePlacement]], default: FilePlacement, visit_type: str
) -> list[PlannedBatch]:
    groups: dict[UploadPlan, list[UploadFile]] = {}
    for file, placement in files:
        provider_id = placement.provider_id or default.provider_id
        service_date = placement.service_date or default.service_date
        place_code = placement.place_code or default.place_code
        if not provider_id or service_date is None or not place_code:
            raise Invalid(f"{file.name}: choose the provider, date of service and place of service")
        groups.setdefault(UploadPlan(provider_id, service_date, place_code, visit_type), []).append(file)
    return list(groups.items())


def due_at(service_date: date, zone: ZoneInfo) -> datetime:
    _, day_after = day_bounds(service_date, zone)
    return day_after + timedelta(hours=get_settings().turnaround_hours)


def billed_codes_for(file: UploadFile) -> tuple[Code, ...]:
    text = file.billed if file.billed is not None else (parse_note_filename(file.name).cpt or "")
    parsed = parse_code_list(text)
    if parsed.invalid:
        raise Invalid(f"{file.name}: not valid codes: {', '.join(parsed.invalid)}")
    return parsed.codes


async def create_upload(
    db: AsyncSession,
    store: ObjectStore,
    actor: Actor,
    batches: list[PlannedBatch],
    *,
    run: str | None = None,
) -> UploadResult:
    uploader = Uploader(actor.practice_id, actor.zone, actor.user.id, UPLOAD_SOURCE, run)
    received = [(plan, [await received_file(file) for file in files]) for plan, files in batches]
    result = await _store_batches(db, store, uploader, received, {})
    record_access(db, actor, UPLOADED_NOTES, detail=result.detail())
    await db.commit()
    return result


async def create_intake_upload(
    db: AsyncSession, store: ObjectStore, practice: Practice, plan: UploadPlan, files: list[UploadFile]
) -> UploadResult:
    result = await stage_intake_upload(db, store, practice, [(plan, files)])
    await db.commit()
    return result


async def stage_intake_upload(
    db: AsyncSession,
    store: ObjectStore,
    practice: Practice,
    batches: list[PlannedBatch],
    *,
    source: str = INTAKE_SOURCE,
    opened: OpenBatches | None = None,
) -> UploadResult:
    uploader = Uploader(practice.id, zone_named(practice.time_zone), None, source)
    result = await _store_batches(db, store, uploader, batches, {} if opened is None else opened)
    record_system_access(db, SYSTEM_ACTORS[source], practice.id, UPLOADED_NOTES, detail=result.detail())
    return result


async def _store_batches(
    db: AsyncSession, store: ObjectStore, uploader: Uploader, batches: list[PlannedBatch], opened: OpenBatches
) -> UploadResult:
    if not batches or not all(files for _, files in batches):
        raise Invalid("add at least one note")
    practice = await db.get_one(Practice, uploader.practice_id)
    for plan, files in batches:
        await _check_plan(db, uploader.practice_id, plan)
        for file in files:
            check_pdf(file.name, file.data)
            billed_codes_for(file)
            _check_payer(practice, file)
    run = await _run_so_far(db, uploader, batches, opened)
    results = []
    for plan, files in batches:
        usual = await _usual_payer(db, practice, plan.provider_id)
        results.append(await _store_batch(db, store, uploader, (plan, files), run, usual=usual))
    return _combined(results)


def _combined(results: list[UploadResult]) -> UploadResult:
    return UploadResult(
        [batch_id for result in results for batch_id in result.batch_ids],
        [name for result in results for name in result.accepted],
        [name for result in results for name in result.duplicates],
        [name for result in results for name in result.sent_before],
    )


def _plan_of(batch: Batch) -> UploadPlan:
    return UploadPlan(batch.provider_id, batch.service_date, batch.place_code, batch.visit_type)


async def _run_so_far(
    db: AsyncSession, uploader: Uploader, batches: list[PlannedBatch], opened: OpenBatches
) -> RunSoFar:
    if uploader.run is None:
        return RunSoFar(opened)
    rows = (
        await db.scalars(
            select(Batch).where(
                Batch.upload_run == uploader.run,
                Batch.practice_id == uploader.practice_id,
                Batch.created_by == uploader.user_id,
                Batch.source == uploader.source,
            )
        )
    ).all()
    opened.update({_plan_of(row): row.id for row in rows})
    if not rows:
        return RunSoFar(opened)
    digests = sorted({file_digest(file) for _, files in batches for file in files})
    stored = await db.scalars(
        select(Note.file_sha256).where(
            Note.practice_id == uploader.practice_id,
            Note.batch_id.in_([row.id for row in rows]),
            Note.file_sha256.in_(digests),
            Note.status != VOIDED,
        )
    )
    return RunSoFar(opened, frozenset(stored.all()))


def _check_payer(practice: Practice, file: UploadFile) -> None:
    if file.payer and not is_active_payer(practice, file.payer):
        raise Invalid(f"{file.name}: {INACTIVE_PAYER}")


async def _usual_payer(db: AsyncSession, practice: Practice, provider_id: str) -> str | None:
    provider = await db.get_one(Provider, provider_id)
    return provider.payer if is_active_payer(practice, provider.payer) else None


def _note_payer(file: UploadFile, usual: str | None) -> str | None:
    if file.payer is None:
        return usual
    return file.payer or None


async def _store_batch(
    db: AsyncSession,
    store: ObjectStore,
    uploader: Uploader,
    planned: PlannedBatch,
    run: RunSoFar,
    *,
    usual: str | None,
) -> UploadResult:
    plan, files = planned
    digests = {file_digest(file) for file in files}
    if not digests - await held_digests(db, uploader.practice_id, digests):
        earlier = run.opened.get(plan) if digests & run.stored else None
        return _held_result([earlier] if earlier else [], [], files, run)
    batch = await _open_batch(db, uploader, plan, run.opened)
    accepted, held = [], []
    for file in files:
        note = await _add_note(db, store, uploader, batch, file, payer=_note_payer(file, usual))
        (accepted if note else held).append(file)
    return _held_result([batch.id], [file.name for file in accepted], held, run)


def _held_result(batch_ids: list[str], accepted: list[str], held: list[UploadFile], run: RunSoFar) -> UploadResult:
    sent_before = [file.name for file in held if file_digest(file) in run.stored]
    duplicates = [file.name for file in held if file_digest(file) not in run.stored]
    return UploadResult(batch_ids, accepted, duplicates, sent_before)


async def _open_batch(db: AsyncSession, uploader: Uploader, plan: UploadPlan, opened: OpenBatches) -> Batch:
    held = await db.get(Batch, opened[plan]) if plan in opened else None
    if held is not None:
        return held
    batch = Batch(
        practice_id=uploader.practice_id,
        provider_id=plan.provider_id,
        service_date=plan.service_date,
        place_code=plan.place_code,
        visit_type=plan.visit_type,
        created_by=uploader.user_id,
        source=uploader.source,
        upload_run=uploader.run,
    )
    db.add(batch)
    await db.flush()
    opened[plan] = batch.id
    return batch


async def _check_plan(db: AsyncSession, practice_id: str, plan: UploadPlan) -> None:
    provider = await db.get(Provider, plan.provider_id, with_for_update=True, populate_existing=True)
    if provider is None or provider.practice_id != practice_id or not provider.active:
        raise NotFound("provider not found")
    place = await db.get(PlaceOfService, plan.place_code)
    if place is None or not place.active:
        raise Invalid("choose an active place of service")
    setting_for(plan.place_code)


async def _add_note(
    db: AsyncSession, store: ObjectStore, uploader: Uploader, batch: Batch, file: UploadFile, *, payer: str | None
) -> Note | None:
    sha256 = file_digest(file)
    if await held_digests(db, uploader.practice_id, {sha256}):
        return None
    billed = billed_codes_for(file)
    facts = parse_note_filename(file.name)
    note_id = new_id()
    key = note_document_key(uploader.practice_id, note_id)
    await store.put(key, file.data, content_type=PDF_TYPE)
    if file.original is not None:
        await store.put(word_original_key(key), file.original, content_type=DOCX_TYPE)
    note = Note(
        id=note_id,
        practice_id=uploader.practice_id,
        batch_id=batch.id,
        provider_id=batch.provider_id,
        file_key=key,
        file_name=file.name[:255],
        file_sha256=sha256,
        file_bytes=len(file.data),
        patient_name=facts.patient_name,
        service_date=batch.service_date,
        visit_type=file.visit_type or batch.visit_type,
        place_code=batch.place_code,
        due_at=due_at(batch.service_date, uploader.zone),
        payer=payer,
    )
    db.add(note)
    await db.flush()
    db.add(_billed_set(note_id, uploader, billed))
    await request_analysis(db, note, reason="upload")
    return note


def file_digest(file: UploadFile) -> str:
    return hashlib.sha256(file.data).hexdigest()


async def held_digests(db: AsyncSession, practice_id: str, digests: Collection[str]) -> set[str]:
    rows = await db.scalars(
        select(Note.file_sha256).where(
            Note.practice_id == practice_id, Note.file_sha256.in_(sorted(digests)), Note.status != VOIDED
        )
    )
    return set(rows.all())


def _billed_set(note_id: str, uploader: Uploader, billed: tuple[Code, ...]) -> CodeSet:
    return CodeSet(
        note_id=note_id,
        kind="billed",
        revision=1,
        reason="upload",
        actor_id=uploader.user_id,
        codes=[code.as_json() for code in billed],
    )


async def received_file(file: UploadFile) -> UploadFile:
    found = await read_note_file(file.name, file.data)
    return replace(file, data=found.pdf, original=found.original)


def file_problem(file: UploadFile) -> str | None:
    try:
        check_pdf(file.name, file.data)
        billed_codes_for(file)
    except Invalid as error:
        return error.message
    return None
