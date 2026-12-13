from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy import func, select, update
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient, ModelReply, ModelRequest, ReviewInputs, ReviewOutcome
from app.ai.errors import ModelRateLimited
from app.core.config import get_settings
from app.core.db import SessionFactory, engine
from app.models import Analysis, AnalysisFailure, ChartUsage, Note, Suggestion, utcnow
from app.services.analysis import REPLACED_WHILE_READ, VOIDED_WHILE_READ, Reviewer, claim_next, run_analysis
from app.services.job_control import POOL_BUSY_REASON
from app.worker import RateLimitPause, process_one
from tests.api.billing_helpers import send_event, stripe_state
from tests.builders import Practice, analysis_deps, marisol_report, practice_with_provider, read_next_note, upload_note
from tests.fakes import FailingReviewer, ScriptedReviewer

QUOTA = "Gemini generate_content was over its quota (ClientError)."
REQUEST = ModelRequest(prompt="Review the note below.", schema=None, system="Answer in JSON.")
REPLY = ModelReply(text="{}", model="gemini-test-001", input_tokens=10, output_tokens=5)
QUOTA_WAITS = [(30, 60), (60, 120), (120, 240), (240, 480), (450, 900)]
SECONDS_OF_SLACK = 5
Change = Callable[[AsyncSession], Awaitable[object]]


async def _queued_note(harness) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    async with SessionFactory() as db:
        return practice, await db.scalar(select(Note.id))


def _reviewer_that(change: Change) -> Reviewer:
    scripted = ScriptedReviewer(marisol_report(), requests=(REQUEST,), replies=(REPLY,))

    async def review(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        async with SessionFactory() as other:
            await change(other)
            await other.commit()
        return await scripted(client, inputs)

    return review


async def _state(note_id: str) -> tuple[Analysis, Note, int]:
    async with SessionFactory() as db:
        latest = select(Analysis).where(Analysis.note_id == note_id).order_by(Analysis.revision.desc()).limit(1)
        analysis = await db.scalar(latest)
        note = await db.get_one(Note, note_id)
        suggestions = await db.scalar(select(func.count()).select_from(Suggestion).where(Suggestion.note_id == note_id))
        return analysis, note, suggestions or 0


async def _due_now(note_id: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(requested_at=utcnow()))
        await db.commit()


async def _failures(note_id: str) -> list[tuple[str, bool]]:
    async with SessionFactory() as db:
        query = select(AnalysisFailure).join(Analysis, Analysis.id == AnalysisFailure.analysis_id)
        rows = await db.scalars(query.where(Analysis.note_id == note_id).order_by(AnalysisFailure.created_at))
        return [(row.error, row.retried) for row in rows]


async def test_no_transaction_or_connection_is_held_while_the_model_reads(harness, icd_catalog):
    await _queued_note(harness)
    scripted = ScriptedReviewer(marisol_report())
    seen: list[tuple[bool, int]] = []
    idle = engine.pool.checkedout()
    async with SessionFactory() as db:
        claimed = await claim_next(db)

        async def review(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
            seen.append((db.in_transaction(), engine.pool.checkedout()))
            return await scripted(client, inputs)

        await run_analysis(db, claimed, analysis_deps(harness, icd_catalog, review))

    assert seen == [(False, idle)]
    analysis, note, suggestions = await _state(claimed.note_id)
    assert (analysis.status, note.status, note.current_analysis_id) == ("succeeded", "ready", analysis.id)
    assert suggestions > 0


async def test_a_note_voided_while_the_model_read_it_keeps_the_run_and_takes_no_findings(harness, icd_catalog):
    _, note_id = await _queued_note(harness)

    async def void(other: AsyncSession) -> None:
        voided = {"status": "voided", "status_before_void": "queued", "voided_at": utcnow(), "void_reason": "test"}
        await other.execute(update(Note).where(Note.id == note_id).values(**voided))

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_that(void)), get_settings()) is True

    analysis, note, suggestions = await _state(note_id)
    assert (analysis.status, analysis.error, analysis.finished_at) == ("superseded", VOIDED_WHILE_READ, None)
    assert (note.status, note.current_analysis_id, suggestions) == ("voided", None, 0)
    assert (analysis.input_tokens, analysis.output_tokens, analysis.report) == (10, 5, None)
    assert analysis.response_key in harness.store.objects
    assert analysis.prompt_key in harness.store.objects


async def test_a_note_whose_pdf_was_replaced_while_the_model_read_it_keeps_the_pdf_it_read(harness, icd_catalog):
    _, note_id = await _queued_note(harness)
    async with SessionFactory() as db:
        read_key = (await db.get_one(Note, note_id)).file_key

    async def replace(other: AsyncSession) -> None:
        replaced = {"file_sha256": "0" * 64, "file_key": f"{read_key}.amended"}
        await other.execute(update(Note).where(Note.id == note_id).values(**replaced))

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_that(replace)), get_settings()) is True

    analysis, note, suggestions = await _state(note_id)
    assert (analysis.status, analysis.error, analysis.document_key) == ("superseded", REPLACED_WHILE_READ, read_key)
    assert (note.current_analysis_id, suggestions) == (None, 0)


async def test_a_read_taken_back_while_the_model_answered_is_left_to_its_new_owner(harness, icd_catalog):
    _, note_id = await _queued_note(harness)

    async def take_back(other: AsyncSession) -> None:
        await other.execute(
            update(Analysis).where(Analysis.note_id == note_id).values(status="queued", started_at=None)
        )

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_that(take_back)), get_settings()) is True

    analysis, note, suggestions = await _state(note_id)
    assert (analysis.status, analysis.response_key, analysis.report, analysis.attempts) == ("queued", None, None, 1)
    assert (note.status, note.current_analysis_id, suggestions) == ("reading", None, 0)
    assert await _failures(note_id) == []


async def test_a_read_set_aside_is_not_the_read_that_bills_the_chart(harness, icd_catalog):
    practice, note_id = await _queued_note(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))

    async def void(other: AsyncSession) -> None:
        voided = {"status": "voided", "status_before_void": "queued", "voided_at": utcnow(), "void_reason": "test"}
        await other.execute(update(Note).where(Note.id == note_id).values(**voided))

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_that(void)), get_settings()) is True
    restored = await harness.client.post(
        f"/api/notes/{note_id}/restore", headers=practice.admin, json={"reason": "voided by mistake"}
    )
    assert restored.status_code == 200, restored.text
    await read_next_note(harness, icd_catalog)

    async with SessionFactory() as db:
        assert (await db.scalars(select(ChartUsage.note_id))).all() == [note_id]


async def test_a_read_over_the_model_quota_waits_longer_each_time_without_using_an_attempt(harness, icd_catalog):
    _, note_id = await _queued_note(harness)
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(ModelRateLimited(QUOTA, status=429)))
    pause = RateLimitPause()

    for shortest, longest in QUOTA_WAITS:
        await _due_now(note_id)
        before = utcnow()
        assert await process_one(deps, get_settings(), pause=pause) is True
        analysis, note, _ = await _state(note_id)
        waited = (analysis.requested_at - before).total_seconds()
        assert shortest <= waited <= longest + SECONDS_OF_SLACK
        assert (analysis.status, analysis.attempts, note.status) == ("queued", 0, "reading")

    assert (pause.strikes, pause.remaining() > 0) == (len(QUOTA_WAITS), True)
    assert await _failures(note_id) == [(QUOTA, True)] * len(QUOTA_WAITS)


async def test_a_read_that_found_no_free_connection_is_read_again_without_using_an_attempt(harness, icd_catalog):
    _, note_id = await _queued_note(harness)
    busy = PoolTimeout("QueuePool limit of size 16 overflow 0 reached, connection timed out, timeout 30.00")
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(busy))

    for _ in range(get_settings().ai_max_attempts + 1):
        await _due_now(note_id)
        assert await process_one(deps, get_settings()) is True

    analysis, note, _ = await _state(note_id)
    assert (analysis.status, analysis.attempts, analysis.error, note.status) == (
        "queued",
        0,
        POOL_BUSY_REASON,
        "reading",
    )
