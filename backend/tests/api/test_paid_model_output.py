from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError

from app.adapters.gemini_limits import ANSWER_TOO_LONG
from app.ai.contracts import ModelClient, ModelReply, ReviewInputs, ReviewOutcome
from app.ai.errors import ModelRateLimited, ModelTooLong, ModelUnavailable
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import ModelPrice, PriceBook
from app.models import Analysis, AnalysisFailure, Note, utcnow
from app.services.job_control import QUOTA_GIVEN_UP, TIMED_OUT_REASON
from app.worker import RateLimitPause, process_one
from tests.api.spend_helpers import FLASH, FLASH_SNAPSHOT, UNLISTED, MeteredReviewer, flash_prices
from tests.builders import analysis_deps, maintenance, practice_with_provider, upload_note
from tests.fakes import FailingReviewer

QUOTA = "Gemini generate_content was over its quota (ClientError)."
SPENT = ModelReply(text="", model=FLASH, input_tokens=12_000, output_tokens=2_500)
SPENT_MICROUSD = 13_500
OUTAGE = "Gemini generate_content was unavailable (ServerError)."


@dataclass
class OneReplyClient:
    reply: ModelReply

    async def generate(
        self, prompt: str, *, schema: dict[str, Any] | None, pdf: bytes | None = None, system: str | None = None
    ) -> ModelReply:
        return self.reply


class StalledReviewer:
    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        await client.generate("review", schema=None)
        await asyncio.sleep(10)
        raise AssertionError("the read went on past its time limit")


async def _queued(harness) -> str:
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    async with SessionFactory() as db:
        return await db.scalar(select(Note.id))


async def _analysis(note_id: str) -> Analysis:
    async with SessionFactory() as db:
        return await db.scalar(select(Analysis).where(Analysis.note_id == note_id))


async def _due_now(note_id: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(requested_at=utcnow()))
        await db.commit()


async def _failures(analysis_id: str) -> list[tuple[str, bool]]:
    async with SessionFactory() as db:
        query = select(AnalysisFailure).where(AnalysisFailure.analysis_id == analysis_id)
        rows = await db.scalars(query.order_by(AnalysisFailure.created_at))
        return [(row.error, row.retried) for row in rows]


async def test_an_answer_cut_at_the_output_limit_records_the_tokens_and_cost_it_spent(harness, icd_catalog):
    note_id = await _queued(harness)
    cut = ModelTooLong(ANSWER_TOO_LONG, spent=(SPENT,))
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(cut), prices=flash_prices())

    assert await process_one(deps, get_settings()) is True

    analysis = await _analysis(note_id)
    assert (analysis.status, analysis.error, analysis.model) == ("failed", ANSWER_TOO_LONG, FLASH)
    assert (analysis.input_tokens, analysis.output_tokens, analysis.cost_microusd) == (12_000, 2_500, SPENT_MICROUSD)
    assert await _failures(analysis.id) == [(ANSWER_TOO_LONG, False)]


async def test_a_read_the_quota_refuses_again_and_again_fails_with_a_clear_reason(harness, icd_catalog, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_quota_refusals", 3)
    note_id = await _queued(harness)
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(ModelRateLimited(QUOTA, status=429)))
    pause = RateLimitPause()

    for _ in range(3):
        await _due_now(note_id)
        assert await process_one(deps, get_settings(), pause=pause) is True

    analysis = await _analysis(note_id)
    given_up = QUOTA_GIVEN_UP
    assert (analysis.status, analysis.error) == ("failed", given_up)
    assert await _failures(analysis.id) == [(QUOTA, True), (QUOTA, True), (given_up, False)]
    async with SessionFactory() as db:
        assert (await db.get_one(Note, note_id)).status == "failed"


async def test_a_read_the_quota_has_refused_for_a_day_fails_on_its_next_refusal(harness, icd_catalog):
    note_id = await _queued(harness)
    first = await _analysis(note_id)
    async with SessionFactory() as db:
        await maintenance(db)
        db.add(
            AnalysisFailure(
                analysis_id=first.id, attempt=1, error=QUOTA, retried=True, created_at=utcnow() - timedelta(hours=25)
            )
        )
        await db.commit()
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(ModelRateLimited(QUOTA, status=429)))

    assert await process_one(deps, get_settings(), pause=RateLimitPause()) is True

    analysis = await _analysis(note_id)
    assert (analysis.status, analysis.error) == ("failed", QUOTA_GIVEN_UP)


async def test_a_read_cut_off_by_its_time_limit_still_records_what_its_finished_call_spent(
    harness, icd_catalog, monkeypatch
):
    monkeypatch.setattr(get_settings(), "ai_job_timeout_seconds", 0.5)
    note_id = await _queued(harness)
    deps = replace(
        analysis_deps(harness, icd_catalog, StalledReviewer(), prices=flash_prices()), client=OneReplyClient(SPENT)
    )

    assert await process_one(deps, get_settings()) is True

    analysis = await _analysis(note_id)
    assert (analysis.status, analysis.error, analysis.model) == ("queued", TIMED_OUT_REASON, FLASH)
    assert (analysis.input_tokens, analysis.output_tokens, analysis.cost_microusd) == (12_000, 2_500, SPENT_MICROUSD)
    assert await _failures(analysis.id) == [(TIMED_OUT_REASON, True)]


async def _paid_failure(harness, icd_catalog) -> str:
    note_id = await _queued(harness)
    outage = ModelUnavailable(OUTAGE, spent=(SPENT,))
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(outage), prices=flash_prices())
    assert await process_one(deps, get_settings()) is True
    return note_id


async def _read_again(harness, icd_catalog, note_id: str, reply: ModelReply, prices: PriceBook) -> Analysis:
    await _due_now(note_id)
    deps = analysis_deps(harness, icd_catalog, MeteredReviewer((reply,)), prices=prices)
    assert await process_one(deps, get_settings()) is True
    return await _analysis(note_id)


@pytest.mark.parametrize(("model", "cost"), [(FLASH, SPENT_MICROUSD + 2_000), (UNLISTED, SPENT_MICROUSD)])
async def test_a_read_that_succeeds_after_a_paid_failure_keeps_what_both_attempts_spent(
    harness, icd_catalog, model, cost
):
    note_id = await _paid_failure(harness, icd_catalog)

    analysis = await _read_again(harness, icd_catalog, note_id, ModelReply("{}", model, 1_000, 500), flash_prices())

    assert (analysis.status, analysis.model, analysis.price_snapshot) == ("succeeded", FLASH, FLASH_SNAPSHOT)
    assert (analysis.input_tokens, analysis.output_tokens, analysis.cost_microusd) == (13_000, 3_000, cost)
    assert await _failures(analysis.id) == [(OUTAGE, True)]


async def test_a_retry_priced_after_a_price_change_adds_its_cost_and_keeps_both_prices(harness, icd_catalog):
    note_id = await _paid_failure(harness, icd_catalog)
    dearer = PriceBook(
        {FLASH: ModelPrice(input=Decimal("1.00"), output=Decimal("3.00"))}, today=lambda: date(2026, 12, 30)
    )

    analysis = await _read_again(harness, icd_catalog, note_id, ModelReply("{}", FLASH, 1_000, 500), dearer)

    later = {f"{FLASH}@2026-12-30": {"input": 1.0, "output": 3.0}}
    assert (analysis.status, analysis.price_snapshot) == ("succeeded", {**FLASH_SNAPSHOT, **later})
    assert analysis.cost_microusd == SPENT_MICROUSD + 2_500


@pytest.mark.parametrize(
    "values",
    [
        {"input_tokens": 11_999},
        {"output_tokens": None},
        {"cost_microusd": 0},
        {"price_snapshot": {}},
        {"price_snapshot": {FLASH: {"input": 0.25, "output": 3.0}}},
    ],
)
async def test_spent_tokens_and_cost_never_shrink_and_a_kept_price_never_changes(harness, icd_catalog, values):
    note_id = await _paid_failure(harness, icd_catalog)
    async with SessionFactory() as db:
        with pytest.raises(DBAPIError, match="only grows"):
            await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(**values))


async def test_spent_tokens_and_cost_may_grow_and_the_prices_may_gain_a_model(harness, icd_catalog):
    note_id = await _paid_failure(harness, icd_catalog)
    grown = {
        "input_tokens": 12_001,
        "output_tokens": 2_500,
        "cost_microusd": SPENT_MICROUSD + 1,
        "price_snapshot": {**FLASH_SNAPSHOT, UNLISTED: {"input": 1.0, "output": 2.0}},
    }
    async with SessionFactory() as db:
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(**grown))
        await db.commit()

    analysis = await _analysis(note_id)
    kept = (analysis.input_tokens, analysis.output_tokens, analysis.cost_microusd, analysis.price_snapshot)
    assert kept == tuple(grown.values())
