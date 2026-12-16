from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, analysis_response_key
from app.ai.contracts import BilledCode, ModelClient, ReviewInputs, ReviewOutcome
from app.ai.prompts.payer import payer_record
from app.codes.billing_codes import Code
from app.codes.em import require_visit_rules
from app.codes.icd import IcdCatalog, IcdRelease
from app.codes.places import setting_for
from app.core.model_prices import PriceBook
from app.models import VOIDED, Analysis, Note, NoteText, Practice, utcnow
from app.services.analysis_records import billed_context, keep_run_inputs, record_failure, save_findings
from app.services.audit_scope import set_aside_outside_codes
from app.services.billed_from_note import NoteBilling, billed_with_note_code
from app.services.chart_usage import record_chart_read
from app.services.code_sets import latest_codes, next_revision
from app.services.coding_conventions import encounter_of
from app.services.copied_text import is_templated_time
from app.services.file_reads import FieldReader, note_answer, transcription_answer
from app.services.findings import build_findings
from app.services.job_control import QUEUED, RUNNING, fair_candidates, regular_first, retry_delay
from app.services.mips_lists import practice_mips_scope
from app.services.model_spend import add_spend
from app.services.note_source import NoteSource, note_source, text_to_keep
from app.services.passage_index import index_note
from app.services.pattern_findings import AUDIT_SECTION, outside_ai_findings, pattern_findings
from app.services.payers import review_payer
from app.services.placement import place_read
from app.services.practice_rules import practice_rules, rules_record
from app.services.reading_limits import refuse_too_long
from app.services.repeat_visit_refresh import refresh_later_visits
from app.services.rule_answers import rule_questions, store_read_answers
from app.services.rule_checks import evaluate_read_note, hold_rules_lock
from app.services.same_visits import lock_visit
from app.services.service_tiers import checks_in_tier
from app.services.upload_matching import note_visit_code
from app.services.visit_types import VISIT_TYPE_READ, visit_type_source

SECTION_BY_CHECK = {"em": "em", "icd": "diagnoses", "cdi": "cdi", "audit": AUDIT_SECTION, "mips": "mips", "hcc": "hcc"}
SUCCEEDED, SUPERSEDED = "succeeded", "superseded"
ERROR_LENGTH = 300
STOPPED_WHILE_READING = "worker stopped while running"
VOIDED_WHILE_READ = "The note was voided while Bodha read it."
REPLACED_WHILE_READ = "The note's PDF was replaced while Bodha read it."
READ_AGAIN_WHILE_READ = "The note was sent to be read again while Bodha read it."
Reviewer = Callable[[ModelClient, ReviewInputs], Awaitable[ReviewOutcome]]
logger = logging.getLogger("bodha.analysis")


@dataclass(frozen=True)
class AnalysisDeps:
    review: Reviewer
    client: ModelClient
    store: ObjectStore
    icd: IcdCatalog
    prices: PriceBook
    fields: FieldReader | None = None


async def request_analysis(db: AsyncSession, note: Note, *, reason: str) -> Analysis:
    analysis = Analysis(note_id=note.id, revision=await next_revision(db, Analysis, note.id), reason=reason, context={})
    db.add(analysis)
    return analysis


async def claim_next(db: AsyncSession, *, largest: int | None = None) -> Analysis | None:
    analysis = await _first_free(db, await fair_candidates(db), largest) or await db.scalar(
        _claimable(largest).order_by(*regular_first()).limit(1)
    )
    if analysis is None:
        return None
    analysis.status, analysis.started_at, analysis.attempts = RUNNING, utcnow(), analysis.attempts + 1
    await db.execute(update(Note).where(Note.id == analysis.note_id, Note.status == "queued").values(status="reading"))
    await db.commit()
    return analysis


def _claimable(largest: int | None) -> Select[tuple[Analysis]]:
    query = (
        select(Analysis)
        .join(Note, Note.id == Analysis.note_id)
        .where(Analysis.status == QUEUED, Analysis.requested_at <= utcnow())
        .with_for_update(skip_locked=True, of=[Analysis, Note])
    )
    return query if largest is None else query.where(Note.file_bytes <= largest)


async def _first_free(db: AsyncSession, analysis_ids: list[str], largest: int | None) -> Analysis | None:
    for analysis_id in analysis_ids:
        found = await db.scalar(_claimable(largest).where(Analysis.id == analysis_id))
        if found is not None:
            return found
    return None


async def run_analysis(db: AsyncSession, analysis: Analysis, deps: AnalysisDeps) -> None:
    analysis_id = analysis.id
    read = await _read_inputs(db, analysis, deps)
    await db.commit()
    await refuse_too_long(read.source.text, read.source.pdf)
    outcome = await deps.review(deps.client, read.inputs)
    stated = await _stated_in_transcription(db, read, outcome, deps)
    if not await still_claimed(db, analysis_id, read.claimed_at):
        await db.rollback()
        logger.warning("analysis %s was taken back while the model read it; its answer is not kept", analysis_id)
        return
    if read.note.project_id is not None:
        await hold_rules_lock(db, read.note.project_id)
    moved = await _moved_on(db, analysis, read.note.file_sha256)
    if moved is not None:
        await _set_aside(db, analysis, read.note, outcome, deps, reason=moved)
        return
    await _keep_read(db, analysis, read, outcome, deps, stated=stated)


@dataclass(frozen=True)
class ReadInputs:
    note: Note
    practice: Practice
    source: NoteSource
    billed: tuple[Code, ...]
    inputs: ReviewInputs
    claimed_at: datetime | None
    release: IcdRelease


async def _read_inputs(db: AsyncSession, analysis: Analysis, deps: AnalysisDeps) -> ReadInputs:
    note = await db.get_one(Note, analysis.note_id)
    require_visit_rules(note.service_date)
    release = deps.icd.for_service_date(note.service_date)
    practice = await db.get_one(Practice, note.practice_id)
    source = await note_source(db, note, deps.store)
    stated = note_visit_code(await note_answer(db, deps.fields, note, source.document))
    billing = await billed_with_note_code(db, note, await latest_codes(db, note.id, "billed"), stated)
    billed = billing.codes
    inputs = await _inputs(db, note, practice, billed, source)
    analysis.text_revision, analysis.context = source.revision, _context(inputs)
    return ReadInputs(note, practice, source, billed, inputs, analysis.started_at, release)


async def _stated_in_transcription(
    db: AsyncSession, read: ReadInputs, outcome: ReviewOutcome, deps: AnalysisDeps
) -> Code | None:
    kept = text_to_keep(read.source, outcome.report)
    if kept is None:
        return None
    answer = await transcription_answer(db, deps.fields, read.note, kept)
    await db.commit()
    return note_visit_code(answer)


async def still_claimed(db: AsyncSession, analysis_id: str, claimed_at: datetime | None) -> bool:
    query = select(Analysis.status, Analysis.started_at).where(Analysis.id == analysis_id).with_for_update()
    status, started_at = (await db.execute(query)).one()
    return status == RUNNING and started_at == claimed_at


async def _moved_on(db: AsyncSession, analysis: Analysis, read_sha256: str) -> str | None:
    query = select(Note.status, Note.file_sha256).where(Note.id == analysis.note_id).with_for_update()
    status, file_sha256 = (await db.execute(query)).one()
    if status == VOIDED:
        return VOIDED_WHILE_READ
    if file_sha256 != read_sha256:
        return REPLACED_WHILE_READ
    if await _asked_again(db, analysis):
        return READ_AGAIN_WHILE_READ
    return None


async def _asked_again(db: AsyncSession, analysis: Analysis) -> bool:
    later = await db.scalar(
        select(Analysis.id)
        .where(
            Analysis.note_id == analysis.note_id,
            Analysis.revision > analysis.revision,
            Analysis.status != SUPERSEDED,
        )
        .limit(1)
    )
    return later is not None


async def _set_aside(
    db: AsyncSession, analysis: Analysis, note: Note, outcome: ReviewOutcome, deps: AnalysisDeps, *, reason: str
) -> None:
    await _record_run(db, analysis, note, outcome, deps)
    await keep_run_inputs(deps.store, analysis, note, outcome)
    analysis.status, analysis.error = SUPERSEDED, reason
    await db.commit()
    logger.info("analysis %s was set aside: %s", analysis.id, reason)


async def _keep_read(
    db: AsyncSession,
    analysis: Analysis,
    read: ReadInputs,
    outcome: ReviewOutcome,
    deps: AnalysisDeps,
    *,
    stated: Code | None,
) -> None:
    note, source = await db.get_one(Note, read.note.id, populate_existing=True), read.source
    await _store_outcome(db, analysis, note, outcome, deps)
    await record_chart_read(db, note, read.practice, analysis)
    await keep_run_inputs(deps.store, analysis, note, outcome)
    billing = NoteBilling(read.billed)
    kept = text_to_keep(source, outcome.report)
    if kept is not None:
        revision = await next_revision(db, NoteText, note.id)
        db.add(NoteText(note_id=note.id, revision=revision, source="document", text=kept))
        analysis.text_revision = revision
        billing = await billed_with_note_code(db, note, read.billed, stated)
    _adopt_patient(note, outcome)
    await index_note(db, note, refresh=True)
    text = kept or source.text
    await _save_read_findings(db, analysis, note, read, outcome, billed=billing.codes, text=text)
    answers = outcome.report.audit.ruleChecks if outcome.report.audit else []
    await store_read_answers(db, note, analysis.id, read.inputs.rule_questions, answers)
    await evaluate_read_note(db, note, text, billing.codes, (analysis.report or {}).get("audit"))
    await lock_visit(db, note)
    await _place_kept_read(db, note, billing)
    await refresh_later_visits(db, note)
    await db.commit()


async def _place_kept_read(db: AsyncSession, note: Note, billing: NoteBilling) -> None:
    if await set_aside_outside_codes(db, note, billing.codes):
        return
    if billing.retyped:
        await _read_again_for_visit_type(db, note)
    else:
        await place_read(db, note)


async def _save_read_findings(
    db: AsyncSession,
    analysis: Analysis,
    note: Note,
    read: ReadInputs,
    outcome: ReviewOutcome,
    *,
    billed: tuple[Code, ...],
    text: str | None,
) -> None:
    findings = build_findings(
        outcome.report,
        billed,
        read.release,
        encounter=await encounter_of(db, note),
        templated_time=await is_templated_time(db, note.id),
        failed_sections=outcome.failed_sections,
    )
    patterns = await pattern_findings(db, note, analysis, billed, at=utcnow())
    drafted = outside_ai_findings(analysis, outcome.report, text)
    save_findings(db, analysis, [*findings, *patterns, *drafted])


async def _read_again_for_visit_type(db: AsyncSession, note: Note) -> None:
    note.status = QUEUED
    await request_analysis(db, note, reason=VISIT_TYPE_READ)


async def _inputs(
    db: AsyncSession, note: Note, practice: Practice, billed: tuple[Code, ...], source: NoteSource
) -> ReviewInputs:
    sections = frozenset(
        SECTION_BY_CHECK[name] for name, on in checks_in_tier(practice).items() if on and name in SECTION_BY_CHECK
    )
    if billed:
        sections = sections | {"code_review"}
    return ReviewInputs(
        sections=sections,
        setting=setting_for(note.place_code),
        place_of_service=note.place_code,
        visit_type=note.visit_type,
        visit_type_source=await visit_type_source(db, note.id),
        service_date=note.service_date,
        billed_codes=tuple(BilledCode(code.code, code.type, code.modifiers, code.units) for code in billed),
        note_text=source.text,
        pdf=source.pdf,
        pdf_layer=source.layer,
        mips_scope=await practice_mips_scope(db, practice.id),
        payer=review_payer(practice, note.payer),
        practice_rules=practice_rules(practice),
        rule_questions=await rule_questions(db, note.project_id) if AUDIT_SECTION in sections else (),
    )


def _context(inputs: ReviewInputs) -> dict[str, Any]:
    scope = inputs.mips_scope
    return {
        "sections": sorted(inputs.sections),
        "setting": inputs.setting,
        "place_of_service": inputs.place_of_service,
        "visit_type": inputs.visit_type,
        "visit_type_source": inputs.visit_type_source,
        "billed": billed_context(inputs.billed_codes),
        "mips_measures": list(scope.listed_ids) if scope else None,
        "practice_measures": [measure.version_id for measure in scope.practice_measures] if scope else [],
        "source": "pdf" if inputs.note_text is None else "text and pdf" if inputs.pdf else "text",
        "payer": payer_record(inputs.payer),
        "practice_rules": rules_record(inputs.practice_rules),
        "rule_questions": [question.id for question in inputs.rule_questions],
    }


async def _store_outcome(
    db: AsyncSession, analysis: Analysis, note: Note, outcome: ReviewOutcome, deps: AnalysisDeps
) -> None:
    await _record_run(db, analysis, note, outcome, deps)
    await db.execute(
        update(Analysis).where(Analysis.note_id == note.id, Analysis.status == SUCCEEDED).values(status=SUPERSEDED)
    )
    analysis.status, analysis.finished_at = SUCCEEDED, utcnow()
    analysis.report = outcome.report.model_dump(mode="json")
    analysis.context = {**analysis.context, "failed_sections": sorted(outcome.failed_sections)}
    note.current_analysis_id = analysis.id


async def _record_run(
    db: AsyncSession, analysis: Analysis, note: Note, outcome: ReviewOutcome, deps: AnalysisDeps
) -> None:
    key = analysis_response_key(note.practice_id, note.id, analysis.revision)
    replies = [{"model": reply.model, "text": reply.text} for reply in outcome.replies]
    await deps.store.put(key, json.dumps({"replies": replies}).encode(), content_type="application/json")
    analysis.response_key = key
    analysis.model = analysis.model or (outcome.replies[-1].model if outcome.replies else None)
    analysis.prompt_version = outcome.prompt_version
    await add_spend(db, analysis, note, outcome.replies, deps.prices)


def _adopt_patient(note: Note, outcome: ReviewOutcome) -> None:
    patient = outcome.report.patient
    note.patient_name = note.patient_name or patient.name
    note.patient_age = note.patient_age if note.patient_age is not None else patient.age
    note.patient_sex = note.patient_sex or patient.sex
    if note.patient_birth_date is None and patient.birth_date is not None and patient.birth_date <= note.service_date:
        note.patient_birth_date = patient.birth_date


async def fail_attempt(db: AsyncSession, analysis: Analysis, error: str, *, retry_in: timedelta | None) -> None:
    await _end_attempt(db, analysis, error, retry_in=retry_in)
    await db.commit()


async def postpone_attempt(db: AsyncSession, analysis: Analysis, error: str, *, retry_in: timedelta) -> None:
    record_failure(db, analysis, error, retry_in=retry_in)
    analysis.error = error[:ERROR_LENGTH]
    analysis.status, analysis.requested_at = QUEUED, utcnow() + retry_in
    analysis.attempts = max(0, analysis.attempts - 1)
    await db.commit()


async def recover_stale_reads(db: AsyncSession, *, older_than: timedelta, max_attempts: int) -> int:
    query = (
        select(Analysis)
        .where(Analysis.status == RUNNING, Analysis.started_at < utcnow() - older_than)
        .order_by(Analysis.started_at, Analysis.id)
        .with_for_update(skip_locked=True)
    )
    stale = (await db.scalars(query)).all()
    for analysis in stale:
        retry_in = retry_delay(analysis.attempts, max_attempts)
        await _end_attempt(db, analysis, STOPPED_WHILE_READING, retry_in=retry_in)
    await db.commit()
    return len(stale)


async def _end_attempt(db: AsyncSession, analysis: Analysis, error: str, *, retry_in: timedelta | None) -> None:
    record_failure(db, analysis, error, retry_in=retry_in)
    analysis.error = error[:ERROR_LENGTH]
    if retry_in is not None:
        analysis.status, analysis.requested_at = QUEUED, utcnow() + retry_in
        return
    analysis.status, analysis.finished_at = "failed", utcnow()
    await db.execute(update(Note).where(Note.id == analysis.note_id, Note.status == "reading").values(status="failed"))
