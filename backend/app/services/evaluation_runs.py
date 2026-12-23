from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, evaluation_response_key
from app.adapters.pdf_text import DocumentUnreadable
from app.ai.contracts import BilledCode, ModelReply, ReviewInputs, ReviewOutcome
from app.ai.errors import ModelError
from app.ai.metering import MeteredClient
from app.ai.prompts.context import labelled_addendum
from app.codes.billing_codes import Code
from app.codes.em import VisitRulesUnavailable, require_visit_rules
from app.codes.icd import IcdReleaseUnavailable
from app.codes.mips_scope import MipsScope, practice_scope
from app.codes.payer_rules import Payer
from app.codes.places import setting_for
from app.core.errors import Unavailable
from app.core.model_prices import PriceBook
from app.models import Analysis, EvalCase, EvalRun, Note, NoteText, Practice, utcnow
from app.services.agreement import compare_elements, elements_from_json, elements_of
from app.services.analysis import AnalysisDeps
from app.services.billed_from_note import with_note_visit_code
from app.services.code_sets import original_codes
from app.services.coding_conventions import encounter_of
from app.services.copied_text import is_templated_time
from app.services.evaluation_scores import evaluation_summary
from app.services.file_reads import stated_answer
from app.services.findings import suggested_claim
from app.services.line_agreement import compare_lines, lines_from_expected, lines_of
from app.services.note_change_history import value_at
from app.services.note_texts import current_texts, note_texts
from app.services.pattern_findings import AUDIT_SECTION
from app.services.payers import review_payer
from app.services.practice_measures import definitions_by_version
from app.services.rule_answers import rule_questions
from app.services.specialty_rules import review_rules
from app.services.upload_matching import note_visit_code
from app.services.visit_types import visit_type_source

__all__ = [
    "RUNS_PER_CASE",
    "CaseUnavailable",
    "case_spend",
    "fail_evaluation",
    "fail_stale_evaluations",
    "next_queued_evaluation",
    "run_evaluation",
    "run_next_evaluation",
]

RUNS_PER_CASE = 2
ERROR_LENGTH = 300
CASE_FAILURES = (ModelError, DocumentUnreadable, IcdReleaseUnavailable, VisitRulesUnavailable, Unavailable)


class CaseUnavailable(Exception):
    pass


async def next_queued_evaluation(db: AsyncSession) -> str | None:
    return await db.scalar(
        select(EvalRun.id).where(EvalRun.status == "queued").order_by(EvalRun.created_at, EvalRun.id).limit(1)
    )


async def run_next_evaluation(db: AsyncSession, deps: AnalysisDeps) -> bool:
    run_id = await next_queued_evaluation(db)
    return run_id is not None and await run_evaluation(db, run_id, deps)


async def run_evaluation(db: AsyncSession, run_id: str, deps: AnalysisDeps) -> bool:
    run = await _claim(db, run_id)
    if run is None:
        return False
    cases = list(
        await db.scalars(
            select(EvalCase).where(EvalCase.practice_id == run.practice_id).order_by(EvalCase.created_at, EvalCase.id)
        )
    )
    results: list[dict[str, Any]] = []
    for case in cases:
        results.append(await _evaluate_case(db, run, case, deps))
        run.results = list(results)
        await db.commit()
    models = sorted({result["model"] for result in results if result.get("model")})
    run.results, run.summary = results, evaluation_summary(results)
    run.model = ", ".join(models)[:80] or run.model
    run.status, run.finished_at = ("done" if run.summary["scored"] else "failed"), utcnow()
    await db.commit()
    return True


async def fail_evaluation(db: AsyncSession, run_id: str, reason: str) -> None:
    run = await db.get_one(EvalRun, run_id)
    run.status, run.finished_at = "failed", utcnow()
    run.summary = {**run.summary, "error": reason[:ERROR_LENGTH]}
    await db.commit()


async def fail_stale_evaluations(db: AsyncSession, *, older_than: timedelta) -> int:
    stale = await db.execute(
        update(EvalRun)
        .where(EvalRun.status == "running", EvalRun.created_at < utcnow() - older_than)
        .values(status="failed", finished_at=utcnow(), summary={"error": "worker stopped while running"})
    )
    await db.commit()
    return stale.rowcount or 0


async def _claim(db: AsyncSession, run_id: str) -> EvalRun | None:
    run = await db.scalar(
        select(EvalRun).where(EvalRun.id == run_id, EvalRun.status == "queued").with_for_update(skip_locked=True)
    )
    if run is None:
        await db.rollback()
        return None
    run.status = "running"
    await db.commit()
    return run


async def _evaluate_case(db: AsyncSession, run: EvalRun, case: EvalCase, deps: AnalysisDeps) -> dict[str, Any]:
    note = await db.get_one(Note, case.note_id)
    base = {"case_id": case.id, "note_id": note.id, "expected": case.expected}
    metered = MeteredClient(deps.client)
    try:
        inputs, billed = await _case_inputs(db, note, deps.store)
        release = deps.icd.for_service_date(note.service_date)
        await db.commit()
        outcomes = [await deps.review(metered, inputs) for _ in range(RUNS_PER_CASE)]
        await _store_replies(deps.store, run, case, outcomes)
    except (CaseUnavailable, *CASE_FAILURES) as error:
        spent = case_spend(metered.spent, deps.prices)
        return {**base, **spent, "error": (str(error) or type(error).__name__)[:ERROR_LENGTH]}
    encounter = await encounter_of(db, note)
    templated = await is_templated_time(db, note.id)
    claims = [
        suggested_claim(outcome.report, billed, release, encounter=encounter, templated_time=templated)
        for outcome in outcomes
    ]
    suggested = [elements_of(codes) for codes in claims]
    reference = lines_from_expected(case.expected, note.place_code)
    fallbacks = sum(_schema_fallbacks(outcome) for outcome in outcomes)
    lines = {"lines": compare_lines(reference, lines_of(claims[0], inputs.place_of_service))} if reference else {}
    return {
        **base,
        **case_spend(metered.spent, deps.prices),
        "prompt_version": outcomes[0].prompt_version,
        "schema_fallbacks": fallbacks,
        "runs": [elements.as_json() for elements in suggested],
        "agreement": compare_elements(elements_from_json(case.expected), suggested[0]),
        "repeat": compare_elements(suggested[0], suggested[1]),
        **lines,
    }


def case_spend(replies: Sequence[ModelReply], prices: PriceBook) -> dict[str, Any]:
    costing = prices.costing(replies) if replies else None
    return {
        "model": replies[-1].model if replies else None,
        "input_tokens": sum(reply.input_tokens for reply in replies),
        "output_tokens": sum(reply.output_tokens for reply in replies),
        "cost_microusd": costing.microusd if costing else None,
    }


def _schema_fallbacks(outcome: ReviewOutcome) -> int:
    calls = zip(outcome.requests, outcome.replies, strict=False)
    return sum(request.schema is not None and reply.schema_applied is False for request, reply in calls)


async def _case_inputs(db: AsyncSession, note: Note, store: ObjectStore) -> tuple[ReviewInputs, tuple[Code, ...]]:
    require_visit_rules(note.service_date)
    analysis = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    sections = (analysis.context or {}).get("sections") if analysis else None
    if analysis is None or not sections:
        raise CaseUnavailable("this note has no review to repeat")
    texts = current_texts(await note_texts(db, note.id))
    text = _note_text(texts)
    stated = note_visit_code(await stated_answer(db, note.practice_id, note.file_sha256))
    billed = with_note_visit_code(await original_codes(db, note.id, "billed"), stated)
    inputs = ReviewInputs(
        sections=frozenset(sections),
        setting=setting_for(note.place_code),
        place_of_service=note.place_code,
        visit_type=note.visit_type,
        visit_type_source=await visit_type_source(db, note.id),
        service_date=note.service_date,
        billed_codes=tuple(BilledCode(code.code, code.type, code.modifiers, code.units) for code in billed),
        note_text=text,
        pdf=await store.get(note.file_key),
        mips_scope=await _repeated_scope(db, analysis.context),
        payer=await _approved_payer(db, note),
        practice_rules=await review_rules(db, await db.get_one(Practice, note.practice_id), note.provider_id),
        rule_questions=await rule_questions(db, note.project_id) if AUDIT_SECTION in sections else (),
    )
    return inputs, billed


async def _approved_payer(db: AsyncSession, note: Note) -> Payer | None:
    practice = await db.get_one(Practice, note.practice_id)
    return review_payer(practice, await value_at(db, note, "payer", note.approved_at))


async def _repeated_scope(db: AsyncSession, context: dict[str, Any]) -> MipsScope | None:
    defined = await definitions_by_version(db, context.get("practice_measures") or [])
    return practice_scope(context.get("mips_measures"), defined)


def _note_text(texts: list[NoteText]) -> str | None:
    if not texts or not texts[0].text.strip():
        return None
    return "\n\n".join(
        text.text if text.source == "document" else labelled_addendum(text.revision, text.text) for text in texts
    )


async def _store_replies(store: ObjectStore, run: EvalRun, case: EvalCase, outcomes: list[ReviewOutcome]) -> None:
    for attempt, outcome in enumerate(outcomes, start=1):
        replies = [{"model": reply.model, "text": reply.text} for reply in outcome.replies]
        key = evaluation_response_key(run.practice_id, run.id, case.id, attempt)
        await store.put(key, json.dumps({"replies": replies}).encode(), content_type="application/json")
