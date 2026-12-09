from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, analysis_response_key
from app.adapters.pdf_text import read_pdf_text
from app.ai.contracts import BilledCode, ModelClient, ReviewInputs, ReviewOutcome
from app.ai.prompts.context import labelled_addendum
from app.ai.prompts.payer import payer_record
from app.codes.billing_codes import Code
from app.codes.icd import IcdCatalog
from app.codes.places import setting_for
from app.core.model_prices import PriceBook
from app.models import Analysis, Note, NoteText, Practice, utcnow
from app.services.analysis_records import billed_context, keep_run_inputs, record_failure, save_findings
from app.services.chart_usage import record_chart_read
from app.services.code_sets import latest_codes, next_revision
from app.services.copied_text import is_templated_time
from app.services.finding import Encounter
from app.services.findings import build_findings
from app.services.job_control import fair_candidates
from app.services.mips_lists import practice_mips_scope
from app.services.note_texts import current_texts, note_texts
from app.services.passage_index import index_note
from app.services.pattern_findings import AUDIT_SECTION, outside_ai_findings, pattern_findings
from app.services.payers import review_payer
from app.services.placement import refresh_placement, refresh_visit_partners
from app.services.practice_rules import practice_rules, rules_record
from app.services.repeat_visit_refresh import refresh_later_visits
from app.services.same_visits import lock_visit
from app.services.service_tiers import checks_in_tier

SECTION_BY_CHECK = {"em": "em", "icd": "diagnoses", "cdi": "cdi", "audit": AUDIT_SECTION, "mips": "mips", "hcc": "hcc"}
Reviewer = Callable[[ModelClient, ReviewInputs], Awaitable[ReviewOutcome]]


@dataclass(frozen=True)
class AnalysisDeps:
    review: Reviewer
    client: ModelClient
    store: ObjectStore
    icd: IcdCatalog
    prices: PriceBook


async def request_analysis(db: AsyncSession, note: Note, *, reason: str) -> Analysis:
    analysis = Analysis(note_id=note.id, revision=await next_revision(db, Analysis, note.id), reason=reason, context={})
    db.add(analysis)
    return analysis


async def claim_next(db: AsyncSession) -> Analysis | None:
    analysis = await _first_free(db, await fair_candidates(db)) or await db.scalar(
        _claimable().order_by(Analysis.requested_at).limit(1)
    )
    if analysis is None:
        return None
    analysis.status, analysis.started_at, analysis.attempts = "running", utcnow(), analysis.attempts + 1
    await db.execute(update(Note).where(Note.id == analysis.note_id, Note.status == "queued").values(status="reading"))
    await db.commit()
    return analysis


def _claimable() -> Select[tuple[Analysis]]:
    return (
        select(Analysis)
        .join(Note, Note.id == Analysis.note_id)
        .where(Analysis.status == "queued", Analysis.requested_at <= utcnow())
        .with_for_update(skip_locked=True, of=[Analysis, Note])
    )


async def _first_free(db: AsyncSession, analysis_ids: list[str]) -> Analysis | None:
    for analysis_id in analysis_ids:
        found = await db.scalar(_claimable().where(Analysis.id == analysis_id))
        if found is not None:
            return found
    return None


async def run_analysis(db: AsyncSession, analysis: Analysis, deps: AnalysisDeps) -> None:
    note = await db.get_one(Note, analysis.note_id)
    practice = await db.get_one(Practice, note.practice_id)
    source = await _note_source(db, note, deps.store)
    billed = await latest_codes(db, note.id, "billed")
    inputs = await _inputs(db, note, practice, billed, source)
    analysis.text_revision, analysis.context = source.revision, _context(inputs)
    outcome = await deps.review(deps.client, inputs)
    await _store_outcome(db, analysis, note, outcome, deps)
    await record_chart_read(db, note, practice, analysis)
    await keep_run_inputs(deps.store, analysis, note, outcome)
    if source.text is None and outcome.report.extracted_text:
        revision = await next_revision(db, NoteText, note.id)
        db.add(NoteText(note_id=note.id, revision=revision, source="document", text=outcome.report.extracted_text))
        analysis.text_revision = revision
    _adopt_patient(note, outcome)
    await index_note(db, note)
    templated = await is_templated_time(db, note.id)
    icd = deps.icd.for_service_date(note.service_date)
    encounter = Encounter(note.place_code, note.service_date)
    findings = build_findings(outcome.report, billed, icd, encounter=encounter, templated_time=templated)
    patterns = await pattern_findings(db, note, analysis, billed, at=utcnow())
    drafted = await outside_ai_findings(db, note, analysis, source.pdf)
    save_findings(db, analysis, [*findings, *patterns, *drafted])
    await lock_visit(db, note)
    await refresh_placement(db, note)
    await refresh_visit_partners(db, note)
    await refresh_later_visits(db, note)
    await db.commit()


@dataclass(frozen=True)
class NoteSource:
    text: str | None
    pdf: bytes
    revision: int | None


async def _note_source(db: AsyncSession, note: Note, store: ObjectStore) -> NoteSource:
    texts = await note_texts(db, note.id)
    current = current_texts(texts)
    pdf = await store.get(note.file_key)
    if current and current[0].text.strip():
        return NoteSource("\n\n".join(_labelled(text) for text in current), pdf, current[-1].revision)
    document = read_pdf_text(pdf)
    if not document.has_text_layer:
        return NoteSource(None, pdf, current[-1].revision if current else None)
    revision = texts[-1].revision + 1 if texts else 1
    db.add(NoteText(note_id=note.id, revision=revision, source="document", text=document.text))
    return NoteSource(document.text, pdf, revision)


def _labelled(text: NoteText) -> str:
    return text.text if text.source == "document" else labelled_addendum(text.revision, text.text)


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
        service_date=note.service_date,
        billed_codes=tuple(BilledCode(code.code, code.type, code.modifiers, code.units) for code in billed),
        note_text=source.text,
        pdf=source.pdf,
        mips_scope=await practice_mips_scope(db, practice.id),
        payer=review_payer(practice, note.payer),
        practice_rules=practice_rules(practice),
    )


def _context(inputs: ReviewInputs) -> dict[str, Any]:
    scope = inputs.mips_scope
    return {
        "sections": sorted(inputs.sections),
        "setting": inputs.setting,
        "place_of_service": inputs.place_of_service,
        "visit_type": inputs.visit_type,
        "billed": billed_context(inputs.billed_codes),
        "mips_measures": list(scope.listed_ids) if scope else None,
        "practice_measures": [measure.version_id for measure in scope.practice_measures] if scope else [],
        "source": "pdf" if inputs.note_text is None else "text and pdf" if inputs.pdf else "text",
        "payer": payer_record(inputs.payer),
        "practice_rules": rules_record(inputs.practice_rules),
    }


async def _store_outcome(
    db: AsyncSession, analysis: Analysis, note: Note, outcome: ReviewOutcome, deps: AnalysisDeps
) -> None:
    key = analysis_response_key(note.practice_id, note.id, analysis.revision)
    replies = [{"model": reply.model, "text": reply.text} for reply in outcome.replies]
    await deps.store.put(key, json.dumps({"replies": replies}).encode(), content_type="application/json")
    await db.execute(
        update(Analysis).where(Analysis.note_id == note.id, Analysis.status == "succeeded").values(status="superseded")
    )
    analysis.status, analysis.finished_at, analysis.response_key = "succeeded", utcnow(), key
    analysis.report = outcome.report.model_dump(mode="json")
    analysis.model = outcome.replies[-1].model if outcome.replies else None
    analysis.prompt_version = outcome.prompt_version
    analysis.input_tokens = sum(reply.input_tokens for reply in outcome.replies)
    analysis.output_tokens = sum(reply.output_tokens for reply in outcome.replies)
    costing = deps.prices.costing(outcome.replies)
    analysis.cost_microusd = costing.microusd if costing else None
    analysis.price_snapshot = costing.snapshot if costing else None
    analysis.context = {**analysis.context, "failed_sections": sorted(outcome.failed_sections)}
    note.current_analysis_id = analysis.id


def _adopt_patient(note: Note, outcome: ReviewOutcome) -> None:
    patient = outcome.report.patient
    note.patient_name = note.patient_name or patient.name
    note.patient_age = note.patient_age if note.patient_age is not None else patient.age
    note.patient_sex = note.patient_sex or patient.sex
    if note.patient_birth_date is None and patient.birth_date is not None and patient.birth_date <= note.service_date:
        note.patient_birth_date = patient.birth_date


async def fail_attempt(db: AsyncSession, analysis: Analysis, error: str, *, retry_in: timedelta | None) -> None:
    record_failure(db, analysis, error, retry_in=retry_in)
    analysis.error = error[:300]
    if retry_in is not None:
        analysis.status, analysis.requested_at = "queued", utcnow() + retry_in
    else:
        analysis.status, analysis.finished_at = "failed", utcnow()
        await db.execute(
            update(Note).where(Note.id == analysis.note_id, Note.status == "reading").values(status="failed")
        )
    await db.commit()


async def stale_running(db: AsyncSession, *, older_than: timedelta) -> list[Analysis]:
    return list(
        (
            await db.scalars(
                select(Analysis).where(Analysis.status == "running", Analysis.started_at < utcnow() - older_than)
            )
        ).all()
    )
