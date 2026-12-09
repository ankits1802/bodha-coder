import asyncio
import logging

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, OperationalError

from app import worker
from app.core.config import get_settings
from app.core.db import DEADLOCK, LOCK_NOT_AVAILABLE, SERIALIZATION_FAILURE, SessionFactory
from app.models import Analysis, AnalysisFailure, Note, utcnow
from app.services.analysis import claim_next
from app.services.job_control import queue_counts, requeue_interrupted
from tests.builders import analysis_deps, marisol_report, practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT, FailingReviewer, ScriptedReviewer

CLAIM_SECONDS = 10
WORKER_LOGGER = "bodha.worker"
UNIQUE_VIOLATION = "23505"


class DriverError(Exception):
    def __init__(self, sqlstate: str) -> None:
        super().__init__(f"sqlstate {sqlstate}")
        self.sqlstate = sqlstate


async def read_failing_with(harness, icd_catalog, sqlstate: str) -> tuple[str, str, AnalysisFailure]:
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    failing = FailingReviewer(OperationalError("UPDATE notes", {}, DriverError(sqlstate)))
    assert await worker.process_one(analysis_deps(harness, icd_catalog, failing), get_settings()) is True
    async with SessionFactory() as db:
        analysis = await db.scalar(select(Analysis))
        failure = await db.scalar(select(AnalysisFailure))
        note = await db.get_one(Note, analysis.note_id)
        return analysis.status, note.status, failure


async def test_an_interrupted_read_goes_back_to_the_queue_without_using_an_attempt(harness):
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    async with SessionFactory() as db:
        assert await queue_counts(db) == (1, 0)
        claimed = await claim_next(db)
        assert (claimed.status, claimed.attempts) == ("running", 1)
        assert await queue_counts(db) == (0, 1)
    async with SessionFactory() as db:
        await requeue_interrupted(db, claimed.id)
    async with SessionFactory() as db:
        analysis = await db.get_one(Analysis, claimed.id)
        note = await db.get_one(Note, analysis.note_id)
        assert (analysis.status, analysis.attempts, note.status) == ("queued", 0, "queued")
        assert await queue_counts(db) == (1, 0)


async def test_requeueing_a_finished_read_changes_nothing(harness):
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    async with SessionFactory() as db:
        claimed = await claim_next(db)
        claimed.status = "succeeded"
        await db.commit()
    async with SessionFactory() as db:
        await requeue_interrupted(db, claimed.id)
        assert (await db.get_one(Analysis, claimed.id)).status == "succeeded"


async def _claimed_practice(db) -> str:
    claimed = await claim_next(db)
    assert claimed is not None
    return (await db.get_one(Note, claimed.note_id)).practice_id


async def test_a_practice_with_a_long_queue_does_not_hold_back_another_practices_notes(harness):
    lakeside = await practice_with_provider(harness)
    for n in range(3):
        sent = await upload_note(harness, lakeside, file_name=f"visit-{n}.pdf", body=f"{NOTE_TEXT} {n}")
        assert sent.status_code == 200, sent.text
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    assert (await upload_note(harness, harbor)).status_code == 200

    async with SessionFactory() as db:
        order = [await _claimed_practice(db) for _ in range(4)]

    assert order == [lakeside.id, harbor.id, lakeside.id, lakeside.id]


async def test_a_claim_passes_over_a_note_another_transaction_holds_and_takes_the_next(harness):
    practice = await practice_with_provider(harness)
    for n in range(2):
        sent = await upload_note(harness, practice, file_name=f"visit-{n}.pdf", body=f"{NOTE_TEXT} {n}")
        assert sent.status_code == 200, sent.text
    oldest = select(Note).join(Analysis, Analysis.note_id == Note.id).order_by(Analysis.requested_at, Analysis.id)

    async with SessionFactory() as holder:
        held = await holder.scalar(oldest.limit(1).with_for_update(of=Note))
        assert held is not None
        held_id = held.id
        async with SessionFactory() as db:
            claimed = await asyncio.wait_for(claim_next(db), timeout=CLAIM_SECONDS)
            assert claimed is not None and claimed.note_id != held_id
            assert await asyncio.wait_for(claim_next(db), timeout=CLAIM_SECONDS) is None
        await holder.rollback()

    async with SessionFactory() as db:
        freed = await claim_next(db)
    assert freed is not None and freed.note_id == held_id


@pytest.mark.parametrize(
    "error",
    [
        OperationalError("SELECT", {}, Exception("deadlock detected")),
        DBAPIError("SELECT", {}, Exception("connection was closed in the middle of operation")),
    ],
)
async def test_a_database_error_while_claiming_leaves_the_worker_reading(
    harness, icd_catalog, monkeypatch, caplog, error
):
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    claims: list[str] = []

    async def failing_once(db):
        claims.append("claim")
        if len(claims) == 1:
            raise error
        return await claim_next(db)

    monkeypatch.setattr(worker, "claim_next", failing_once)
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(marisol_report()))

    caplog.set_level(logging.WARNING, logger=WORKER_LOGGER)
    assert await worker.process_one(deps, get_settings()) is False
    warnings = [record.getMessage() for record in caplog.records if record.name == WORKER_LOGGER]
    assert warnings == [f"claiming the next analysis failed ({type(error).__name__}); trying again on the next poll"]
    async with SessionFactory() as db:
        assert await queue_counts(db) == (1, 0)
    await read_next_note(harness, icd_catalog)
    assert len(claims) == 2


@pytest.mark.parametrize("sqlstate", [DEADLOCK, SERIALIZATION_FAILURE, LOCK_NOT_AVAILABLE])
async def test_a_read_that_meets_a_lock_held_by_another_change_is_read_again(harness, icd_catalog, sqlstate):
    analysis, note, failure = await read_failing_with(harness, icd_catalog, sqlstate)

    assert (analysis, note) == ("queued", "reading")
    assert (failure.error, failure.retried) == (worker.LOCK_CONFLICT_REASON, True)
    async with SessionFactory() as db:
        await db.execute(update(Analysis).values(requested_at=utcnow()))
        await db.commit()
    await read_next_note(harness, icd_catalog)
    async with SessionFactory() as db:
        assert (await db.scalar(select(Note.status))) == "ready"


async def test_any_other_database_error_still_fails_the_read(harness, icd_catalog):
    analysis, note, failure = await read_failing_with(harness, icd_catalog, UNIQUE_VIOLATION)

    assert (analysis, note) == ("failed", "failed")
    assert (failure.error, failure.retried) == (
        "Something went wrong while reading this note (OperationalError).",
        False,
    )
