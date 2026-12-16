from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import dataclass, field, replace
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app import worker
from app.ai.contracts import ModelClient, ModelReply, ReviewInputs, ReviewOutcome
from app.core.config import Settings, get_settings
from app.core.db import SessionFactory
from app.models import Analysis, AnalysisFailure, Note
from app.schedule import every
from app.services.analysis import AnalysisDeps
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.api.rule_answer_helpers import (
    FAKE_MODEL,
    ROS_QUESTION,
    answered,
    fake_prices,
    project_checks,
    question_rule,
    read_into,
    start_checks_as_shown,
)
from tests.builders import BILLED, Harness, analysis_deps, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT
from tests.timing import promptly

FIRST_ASK = "the first part of the read"
SECOND_ASK = "the second part of the read"
IDLE_JOBS = 3
IDLE_SECONDS = 3600
WORKER_LOGGER = "bodha.worker"
INPUT_TOKENS, OUTPUT_TOKENS = 100, 50
ONE_CALL_MICROUSD = INPUT_TOKENS * 1000 + OUTPUT_TOKENS * 2000


@dataclass
class BlockingModel:
    blocked_at: int
    calls: list[str] = field(default_factory=list)
    waiting: int = 0
    all_waiting: asyncio.Event = field(default_factory=asyncio.Event)

    async def generate(
        self, prompt: str, *, schema: dict[str, Any] | None, pdf: bytes | None = None, system: str | None = None
    ) -> ModelReply:
        self.calls.append(prompt)
        if prompt == FIRST_ASK:
            return ModelReply(text="{}", model=FAKE_MODEL, input_tokens=INPUT_TOKENS, output_tokens=OUTPUT_TOKENS)
        self.waiting += 1
        if self.waiting == self.blocked_at:
            self.all_waiting.set()
        await asyncio.Event().wait()
        raise AssertionError("a waiting call ends only when it is cancelled")


@dataclass
class UnreadableThenWaiting:
    calls: int = 0
    all_waiting: asyncio.Event = field(default_factory=asyncio.Event)

    async def generate(
        self, prompt: str, *, schema: dict[str, Any] | None, pdf: bytes | None = None, system: str | None = None
    ) -> ModelReply:
        self.calls += 1
        if self.calls == 1:
            return ModelReply(text="not json", model=FAKE_MODEL, input_tokens=INPUT_TOKENS, output_tokens=OUTPUT_TOKENS)
        self.all_waiting.set()
        await asyncio.Event().wait()
        raise AssertionError("a waiting call ends only when it is cancelled")


async def review_until_stopped(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
    await client.generate(FIRST_ASK, schema=None)
    await client.generate(SECOND_ASK, schema=None)
    raise AssertionError("the second call never answers")


async def nothing_due() -> None:
    return None


def idle_jobs(deps: AnalysisDeps, settings: Settings) -> list[Awaitable[None]]:
    slots = asyncio.Semaphore(1)
    return [every(slots, IDLE_SECONDS, f"idle job {number}", nothing_due) for number in range(IDLE_JOBS)]


def blocking_deps(harness: Harness, icd_catalog, model: BlockingModel) -> AnalysisDeps:
    return replace(analysis_deps(harness, icd_catalog, review_until_stopped, prices=fake_prices()), client=model)


def worker_settings(role: str, loops: int) -> Settings:
    return get_settings().model_copy(update={"worker_role": role, "ai_workers": loops})


async def serve_until_waiting(
    deps: AnalysisDeps, settings: Settings, model: BlockingModel | UnreadableThenWaiting
) -> None:
    stopping = asyncio.Event()
    serving = asyncio.ensure_future(worker.serve(worker.process_loops(deps, settings), stopping))
    try:
        await promptly(model.all_waiting.wait())
    finally:
        stopping.set()
        await promptly(serving)


async def analyses(status: str) -> list[tuple[Any, ...]]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(
                Analysis.attempts,
                Analysis.started_at,
                Analysis.input_tokens,
                Analysis.output_tokens,
                Analysis.cost_microusd,
                Analysis.model,
                Note.status,
            )
            .join(Note, Note.id == Analysis.note_id)
            .where(Analysis.status == status)
        )
        return [tuple(row) for row in rows.all()]


async def failures() -> int:
    async with SessionFactory() as db:
        return int(await db.scalar(select(func.count(AnalysisFailure.id))))


HANDED_BACK = (0, None, INPUT_TOKENS, OUTPUT_TOKENS, ONE_CALL_MICROUSD, FAKE_MODEL, "queued")


async def test_a_stopped_reader_hands_every_read_back_with_its_spend_and_its_idle_loop_ends(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    for number in (1, 2):
        sent = await upload_note(harness, practice, file_name=f"visit-{number}.pdf", body=f"{NOTE_TEXT} {number}")
        assert sent.status_code == 200, sent.text
    model = BlockingModel(blocked_at=2)

    await serve_until_waiting(blocking_deps(harness, icd_catalog, model), worker_settings(worker.READER, 3), model)

    assert await analyses("queued") == [HANDED_BACK, HANDED_BACK]
    assert await analyses("running") == []
    assert await failures() == 0
    assert sorted(model.calls) == [FIRST_ASK, FIRST_ASK, SECOND_ASK, SECOND_ASK]


async def test_a_stopped_worker_hands_back_its_read_and_rule_check_while_its_idle_jobs_end(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for index in (1, 2):
        await read_into(harness, practice, icd_catalog, project, index, report=answered())
    await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    started = await start_checks_as_shown(harness, practice, project)
    assert started.status_code == 200, started.text
    uploaded = await upload_into(harness, practice, project, {file_for(3): BILLED})
    assert uploaded.status_code == 200, uploaded.text
    monkeypatch.setattr(worker, "scheduled_jobs", idle_jobs)
    model = BlockingModel(blocked_at=2)

    await serve_until_waiting(blocking_deps(harness, icd_catalog, model), worker_settings("all", 2), model)

    assert await analyses("queued") == [HANDED_BACK]
    assert await analyses("running") == []
    checks = [
        (check.status, check.attempts, check.started_at, check.cost_microusd) for check in await project_checks(project)
    ]
    assert checks == [("queued", 0, None, None), ("queued", 0, None, None)]
    assert (len(model.calls), model.calls.count(FIRST_ASK), model.calls.count(SECOND_ASK)) == (3, 1, 1)


async def refuse_requeue(*_: object, **__: object) -> None:
    raise OperationalError("UPDATE analyses", {}, ConnectionError("connection lost"))


async def test_a_hand_back_that_fails_is_logged_and_the_stop_still_ends_the_loop(
    harness, icd_catalog, monkeypatch, caplog
):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    monkeypatch.setattr(worker, "requeue_interrupted", refuse_requeue)
    caplog.set_level(logging.ERROR, logger=WORKER_LOGGER)
    model = BlockingModel(blocked_at=1)

    await serve_until_waiting(blocking_deps(harness, icd_catalog, model), worker_settings(worker.READER, 1), model)

    [(attempts, *_)] = await analyses("running")
    assert attempts == 1
    errors = [record.getMessage() for record in caplog.records if record.name == WORKER_LOGGER]
    assert any("could not be handed back on shutdown" in message for message in errors)
    assert model.calls == [FIRST_ASK, SECOND_ASK]


async def test_a_check_stopped_while_its_answer_is_asked_again_goes_back_with_the_first_calls_spend(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for index in (1, 2):
        await read_into(harness, practice, icd_catalog, project, index, report=answered())
    await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    assert (await start_checks_as_shown(harness, practice, project)).status_code == 200
    monkeypatch.setattr(worker, "scheduled_jobs", idle_jobs)
    model = UnreadableThenWaiting()
    deps = replace(analysis_deps(harness, icd_catalog, review_until_stopped, prices=fake_prices()), client=model)

    await serve_until_waiting(deps, worker_settings("all", 1), model)

    checks = {
        (check.status, check.attempts, check.input_tokens, check.cost_microusd, check.error)
        for check in await project_checks(project)
    }
    assert checks == {
        ("queued", 0, INPUT_TOKENS, ONE_CALL_MICROUSD, None),
        ("queued", 0, None, None, None),
    }
    assert model.calls == 2
