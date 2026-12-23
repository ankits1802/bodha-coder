from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import DEFAULT_GEMINI_MODEL
from app.core.db import SessionFactory
from app.models import EvalRun, SourceRead, User
from app.models.quality import AuditRuleDraft
from app.services.expenditure import month_to_date
from tests.api.spend_helpers import hq_headers
from tests.builders import practice_with_provider
from tests.sources import held_and_read

PATH = "/api/hq/expenditure"
ADMIN = "admin@lakeside.example.com"


def _around_today() -> dict[str, str]:
    today = datetime.now(UTC).date()
    return {"from": (today - timedelta(days=1)).isoformat(), "to": (today + timedelta(days=1)).isoformat()}


async def _add_drafts_and_an_evaluation(practice_id: str) -> None:
    async with SessionFactory() as db:
        admin = await db.scalar(select(User.id).where(User.email == ADMIN))
        for cost in (2_500, None):
            db.add(
                AuditRuleDraft(
                    practice_id=practice_id,
                    created_by=admin,
                    text="Check the review of systems.",
                    answer={},
                    model=DEFAULT_GEMINI_MODEL,
                    input_tokens=2_000,
                    output_tokens=500,
                    cost_microusd=cost,
                )
            )
        read = {"input_tokens": 40_000, "output_tokens": 4_000, "cost_microusd": 32_000}
        cases = [read, {**read, "error": "model down"}, {"error": "the note has no document"}]
        db.add(
            EvalRun(
                practice_id=practice_id,
                model=DEFAULT_GEMINI_MODEL,
                prompt_version="2026.12.7",
                status="failed",
                results=cases,
                finished_at=datetime.now(UTC),
            )
        )
        await db.commit()


async def test_rule_drafts_and_evaluation_reads_are_counted_in_the_spend_report(harness):
    practice = await practice_with_provider(harness)
    await _add_drafts_and_an_evaluation(practice.id)

    report = (await harness.client.get(PATH, headers=await hq_headers(harness), params=_around_today())).json()

    assert report["other_calls"] == {
        "rule_drafts": {
            "calls": 2,
            "input_tokens": 4_000,
            "output_tokens": 1_000,
            "cost_usd": 0.0,
            "unpriced_calls": 1,
        },
        "evaluations": {
            "calls": 2,
            "input_tokens": 80_000,
            "output_tokens": 8_000,
            "cost_usd": 0.06,
            "unpriced_calls": 0,
        },
        "file_splits": {
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "unpriced_calls": 0,
        },
    }


async def test_finding_the_notes_in_a_file_is_counted_in_the_spend_report(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source = await held_and_read(harness, icd_catalog, practice.admin)
    async with SessionFactory() as db:
        [read] = (await db.scalars(select(SourceRead).where(SourceRead.source_id == source["id"]))).all()
        read.input_tokens, read.output_tokens, read.cost_microusd = 12_000, 900, 30_000
        await db.commit()

    report = (await harness.client.get(PATH, headers=await hq_headers(harness), params=_around_today())).json()

    assert report["other_calls"]["file_splits"] == {
        "calls": 1,
        "input_tokens": 12_000,
        "output_tokens": 900,
        "cost_usd": 0.03,
        "unpriced_calls": 0,
    }


async def test_the_month_so_far_is_the_sum_of_every_kind_of_call_the_spend_page_shows(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _add_drafts_and_an_evaluation(practice.id)
    source = await held_and_read(harness, icd_catalog, practice.admin)
    async with SessionFactory() as db:
        read = (await db.scalars(select(SourceRead).where(SourceRead.source_id == source["id"]))).one()
        read.cost_microusd = 30_000
        await db.commit()
        month = await month_to_date(db, datetime.now(UTC).date())

    assert (month["cost_usd"], month["unpriced_analyses"]) == (0.09, 1)
