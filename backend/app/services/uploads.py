from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, note_document_key, word_original_key
from app.codes.billing_codes import Code, parse_code_list
from app.codes.places import setting_for
from app.core.calendar import today_in, zone_named
from app.core.deadlines import Deadline
from app.core.deps import Actor
from app.core.errors import Invalid, NotFound
from app.models import VOIDED, Batch, CodeSet, Note, PlaceOfService, Practice, Provider, new_id
from app.models.upload_runs import EHR_CHANNEL, EMAIL_CHANNEL, FOLDER_CHANNEL
from app.services.analysis import request_analysis
from app.services.audit_log import SystemActor, record_access, record_system_access
from app.services.audit_projects import hold_project_open
from app.services.file_reads import FileReading, SentFile, stored_answer
from app.services.held_files import held_digests, unless_held
from app.services.note_files import DOCX_TYPE, PDF_TYPE, REQUEST_READING_SECONDS, check_pdf, read_note_file
from app.services.payers import INACTIVE_PAYER, is_active_payer, usual_payer
from app.services.same_visits import Visit, visit_held
from app.services.several_notes import read_single_notes
from app.services.trial_limits import ensure_trial_room
from app.services.upload_dates import due_at, service_date_problem
from app.services.upload_matching import SeenPatient, named_codes_text, seen_patient
from app.services.upload_results import UploadResult, combined_results
from app.services.upload_runs import RunOwner, refuse_other_run, system_run, upload_run
from app.services.visit_types import upload_visit_type, visit_type_records

UPLOADED_NOTES = "uploaded notes"
UPLOAD_SOURCE = "upload"
INTAKE_SOURCE = "intake"
FHIR_SOURCE = "fhir"
INTAKE_ACTOR = SystemActor("bodha-intake", "Bodha intake")
FHIR_ACTOR = SystemActor("bodha-ehr", "Bodha EHR connection")
SYSTEM_ACTORS = {INTAKE_SOURCE: INTAKE_ACTOR, FHIR_SOURCE: FHIR_ACTOR}
SOURCE_CHANNELS = {INTAKE_SOURCE: EMAIL_CHANNEL, FHIR_SOURCE: EHR_CHANNEL}
NO_PAYER = ""
ACCEPTED, HELD, SAME_VISIT = "accepted", "held", "same_visit"


@dataclass(frozen=True)
class UploadFile:
    name: str
    data: bytes
    billed: str | None
    visit_type: str | None
    payer: str | None = None
    original: bytes | None = None
    upload_anyway: bool = False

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
class Uploader:
    practice_id: str
    zone: ZoneInfo
    user_id: str | None
    source: str
    run: str | None = None
    project_id: str | None = None


PlannedBatch = tuple[UploadPlan, list[UploadFile]]
OpenBatches = dict[UploadPlan, str]


@dataclass(frozen=True)
class RunSoFar:
    opened: OpenBatches
    stored: frozenset[str] = frozenset()


def grouped_files(
    files: list[tuple[UploadFile, FilePlacement]], default: FilePlacement, visit_type: str, *, today: date
) -> list[PlannedBatch]:
    groups: dict[UploadPlan, list[UploadFile]] = {}
    for file, placement in files:
        provider_id = placement.provider_id or default.provider_id
        service_date = placement.service_date or default.service_date
        place_code = placement.place_code or default.place_code
        if not provider_id or service_date is None or not place_code:
            raise Invalid(f"{file.name}: choose the provider, date of service and place of service")
        if problem := service_date_problem(service_date, today):
            raise Invalid(f"{file.name}: {problem}")
        groups.setdefault(UploadPlan(provider_id, service_date, place_code, visit_type), []).append(file)
    return list(groups.items())


def billed_codes_for(file: UploadFile) -> tuple[Code, ...]:
    parsed = parse_code_list(file.billed or "")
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
    project_id: str | None = None,
    reading: FileReading,
) -> UploadResult:
    owner = RunOwner(actor.practice_id, actor.user.id, project_id)
    await refuse_other_run(db, owner, run)
    await ensure_trial_room(db, actor.own_practice, sum(len(files) for _, files in batches))
    until = Deadline.after(REQUEST_READING_SECONDS)
    received = [(plan, [await received_file(file, until=until) for file in files]) for plan, files in batches]
    sent = [SentFile(file.name, file_digest(file), file.data) for _, files in received for file in files]
    await read_single_notes(db, reading, actor.own_practice, sent, until=until)
    await hold_project_open(db, project_id)
    run_id = await upload_run(db, owner, run)
    uploader = Uploader(actor.practice_id, actor.zone, actor.user.id, UPLOAD_SOURCE, run_id, project_id=project_id)
    named = [(plan, [await _named_billing(db, actor.practice_id, file) for file in files]) for plan, files in received]
    result = await _store_batches(db, store, uploader, named, {})
    record_access(db, actor, UPLOADED_NOTES, detail=result.detail())
    await db.commit()
    return replace(result, run_id=run_id)


async def _named_billing(db: AsyncSession, practice_id: str, file: UploadFile) -> UploadFile:
    if file.billed is not None:
        return file
    return replace(file, billed=named_codes_text(await stored_answer(db, practice_id, file_digest(file))))


async def create_intake_upload(
    db: AsyncSession,
    store: ObjectStore,
    practice: Practice,
    plan: UploadPlan,
    files: list[UploadFile],
    *,
    opened: OpenBatches | None = None,
) -> UploadResult:
    async with db.begin_nested():
        result = await stage_intake_upload(db, store, practice, [(plan, files)], channel=FOLDER_CHANNEL, opened=opened)
    await db.commit()
    return result


async def stage_intake_upload(
    db: AsyncSession,
    store: ObjectStore,
    practice: Practice,
    batches: list[PlannedBatch],
    *,
    source: str = INTAKE_SOURCE,
    channel: str | None = None,
    opened: OpenBatches | None = None,
) -> UploadResult:
    run_id = await system_run(db, practice, channel or SOURCE_CHANNELS[source])
    uploader = Uploader(practice.id, zone_named(practice.time_zone), None, source, run_id)
    result = await _store_batches(db, store, uploader, batches, {} if opened is None else opened)
    record_system_access(db, SYSTEM_ACTORS[source], practice.id, UPLOADED_NOTES, detail=result.detail())
    return replace(result, run_id=run_id)


async def _store_batches(
    db: AsyncSession, store: ObjectStore, uploader: Uploader, batches: list[PlannedBatch], opened: OpenBatches
) -> UploadResult:
    if not batches or not all(files for _, files in batches):
        raise Invalid("add at least one note")
    practice = await db.get_one(Practice, uploader.practice_id)
    for plan, files in batches:
        await _check_plan(db, uploader, plan)
        for file in files:
            check_pdf(file.name, file.data)
            billed_codes_for(file)
            _check_payer(practice, file)
    run = await _run_so_far(db, uploader, batches, opened)
    results = []
    for plan, files in batches:
        usual = await usual_payer(db, practice, plan.provider_id)
        results.append(await _store_batch(db, store, uploader, (plan, files), run, usual=usual))
    return combined_results(results)


def _plan_of(batch: Batch) -> UploadPlan:
    return UploadPlan(batch.provider_id, batch.service_date, batch.place_code, batch.visit_type)


async def _run_so_far(
    db: AsyncSession, uploader: Uploader, batches: list[PlannedBatch], opened: OpenBatches
) -> RunSoFar:
    if uploader.run is None or uploader.source != UPLOAD_SOURCE:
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
    outcomes = [
        (file, await _add_note(db, store, uploader, plan, file, opened=run.opened, payer=_note_payer(file, usual)))
        for file in files
    ]
    held = [file for file, outcome in outcomes if outcome == HELD]
    sent_before = [file.name for file in held if file_digest(file) in run.stored]
    kept = any(outcome == ACCEPTED for _, outcome in outcomes) or bool(sent_before)
    batch_id = run.opened.get(plan) if kept else None
    return UploadResult(
        [batch_id] if batch_id else [],
        [file.name for file, outcome in outcomes if outcome == ACCEPTED],
        [file.name for file in held if file_digest(file) not in run.stored],
        sent_before,
        [file.name for file, outcome in outcomes if outcome == SAME_VISIT],
    )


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
    return batch


async def _check_plan(db: AsyncSession, uploader: Uploader, plan: UploadPlan) -> None:
    if problem := service_date_problem(plan.service_date, today_in(uploader.zone)):
        raise Invalid(problem)
    provider = await db.get(Provider, plan.provider_id, with_for_update=True, populate_existing=True)
    if provider is None or provider.practice_id != uploader.practice_id or not provider.active:
        raise NotFound("provider not found")
    place = await db.get(PlaceOfService, plan.place_code)
    if place is None or not place.active:
        raise Invalid("choose an active place of service")
    setting_for(plan.place_code)


async def _add_note(
    db: AsyncSession,
    store: ObjectStore,
    uploader: Uploader,
    plan: UploadPlan,
    file: UploadFile,
    *,
    opened: OpenBatches,
    payer: str | None,
) -> str:
    sha256 = file_digest(file)
    if await held_digests(db, uploader.practice_id, {sha256}, project_id=uploader.project_id):
        return HELD
    seen = seen_patient(await stored_answer(db, uploader.practice_id, sha256), on=today_in(uploader.zone))
    if await _visit_seen_before(db, uploader, plan, file, seen):
        return SAME_VISIT
    note = _new_note(uploader, plan, file, sha256, payer=payer)
    note.patient_name = seen.name

    async def place() -> None:
        note.batch_id = (await _open_batch(db, uploader, plan, opened)).id
        db.add(note)

    if not await unless_held(db, place):
        return HELD
    opened[plan] = note.batch_id
    await store.put(note.file_key, file.data, content_type=PDF_TYPE)
    if file.original is not None:
        await store.put(word_original_key(note.file_key), file.original, content_type=DOCX_TYPE)
    billed = billed_codes_for(file)
    db.add(_billed_set(note.id, uploader, billed))
    choice = upload_visit_type(file.visit_type, plan.visit_type, billed)
    db.add_all(visit_type_records(note, choice, batch=plan.visit_type, user_id=uploader.user_id))
    await request_analysis(db, note, reason="upload")
    return ACCEPTED


async def _visit_seen_before(
    db: AsyncSession, uploader: Uploader, plan: UploadPlan, file: UploadFile, seen: SeenPatient
) -> bool:
    if uploader.source != UPLOAD_SOURCE or file.upload_anyway:
        return False
    visit = Visit(plan.provider_id, plan.service_date, seen.name, seen.birth_date, uploader.project_id)
    return await visit_held(db, uploader.practice_id, visit)


def _new_note(uploader: Uploader, plan: UploadPlan, file: UploadFile, sha256: str, *, payer: str | None) -> Note:
    note_id = new_id()
    return Note(
        id=note_id,
        practice_id=uploader.practice_id,
        provider_id=plan.provider_id,
        file_key=note_document_key(uploader.practice_id, note_id),
        file_name=file.name[:255],
        file_sha256=sha256,
        file_bytes=len(file.data),
        service_date=plan.service_date,
        visit_type=upload_visit_type(file.visit_type, plan.visit_type, billed_codes_for(file)).visit_type,
        place_code=plan.place_code,
        due_at=due_at(plan.service_date, uploader.zone),
        payer=payer,
        project_id=uploader.project_id,
    )


def file_digest(file: UploadFile) -> str:
    return hashlib.sha256(file.data).hexdigest()


def _billed_set(note_id: str, uploader: Uploader, billed: tuple[Code, ...]) -> CodeSet:
    return CodeSet(
        note_id=note_id,
        kind="billed",
        revision=1,
        reason="upload",
        actor_id=uploader.user_id,
        codes=[code.as_json() for code in billed],
    )


async def received_file(file: UploadFile, *, until: Deadline | None = None) -> UploadFile:
    found = await read_note_file(file.name, file.data, until=until)
    return replace(file, data=found.pdf, original=found.original)


def file_problem(file: UploadFile) -> str | None:
    try:
        check_pdf(file.name, file.data)
        billed_codes_for(file)
    except Invalid as error:
        return error.message
    return None
