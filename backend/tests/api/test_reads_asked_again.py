from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date

import pytest
from sqlalchemy import func, select, update

from app.ai.contracts import ModelClient, ReviewInputs, ReviewOutcome
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, Note, Suggestion, utcnow
from app.services.analysis import READ_AGAIN_WHILE_READ, Reviewer, request_analysis
from app.worker import process_one
from tests.api.inbox_helpers import ask_provider
from tests.api.review_helpers import provider_requests, provider_session, sign_answers
from tests.builders import (
    analysis_deps,
    marisol_report,
    practice_with_provider,
    read_next_note,
    reviewed_note,
    upload_note,
)
from tests.fakes import ScriptedReviewer
from tests.timing import promptly

ANSWER = [{"key": "dx:N18.30", "choice": "Yes"}]
ADDENDUM_LABEL = "ADDENDUM (revision"
AGE_SET_MEANWHILE = 68
MOVED_DAY = date(2026, 11, 24)
HOLD_SECONDS = 0.5


async def _queued_note(harness) -> str:
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    async with SessionFactory() as db:
        return await db.scalar(select(Note.id))


async def _ask_again(note_id: str, reason: str, *, later: str | None = None, note_status: str | None = None) -> None:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        asked = await request_analysis(db, note, reason=reason)
        note.status = note_status or "queued"
        if later is not None:
            asked.status, asked.started_at = later, utcnow()
        await db.commit()


async def _analyses(note_id: str) -> list[tuple[int, str, str, str | None]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(Analysis).where(Analysis.note_id == note_id).order_by(Analysis.revision))
        return [(row.revision, row.reason, row.status, row.error) for row in rows]


async def _note(note_id: str) -> tuple[str, str | None, int]:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        found = await db.scalar(select(func.count()).select_from(Suggestion).where(Suggestion.note_id == note_id))
        return note.status, note.current_analysis_id, found or 0


async def _current(note_id: str) -> tuple[str, str, int]:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        kept = await db.get_one(Analysis, note.current_analysis_id)
        return note.status, kept.reason, kept.revision


def _reviewer_meanwhile(change: Callable[[], Awaitable[None]]) -> Reviewer:
    scripted = ScriptedReviewer(marisol_report())

    async def review(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        await change()
        return await scripted(client, inputs)

    return review


async def test_a_read_asked_for_again_while_the_model_read_is_set_aside_and_the_new_one_waits(harness, icd_catalog):
    note_id = await _queued_note(harness)

    async def ask_again() -> None:
        await _ask_again(note_id, "addendum")

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_meanwhile(ask_again)), get_settings())

    assert await _analyses(note_id) == [
        (1, "upload", "superseded", READ_AGAIN_WHILE_READ),
        (2, "addendum", "queued", None),
    ]
    assert await _note(note_id) == ("queued", None, 0)

    await read_next_note(harness, icd_catalog)

    assert await _current(note_id) == ("ready", "addendum", 2)


@pytest.mark.parametrize(
    ("later", "note_status"), [("running", "reading"), ("succeeded", "ready"), ("failed", "failed")]
)
async def test_a_read_older_than_one_already_taken_up_never_places_the_note(harness, icd_catalog, later, note_status):
    note_id = await _queued_note(harness)

    async def taken_up() -> None:
        await _ask_again(note_id, "retry", later=later, note_status=note_status)

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_meanwhile(taken_up)), get_settings())

    assert await _analyses(note_id) == [
        (1, "upload", "superseded", READ_AGAIN_WHILE_READ),
        (2, "retry", later, None),
    ]
    assert await _note(note_id) == (note_status, None, 0)


async def test_a_read_kept_is_placed_on_the_note_as_it_stands_after_the_model_answered(harness, icd_catalog):
    note_id = await _queued_note(harness)

    async def changed_meanwhile() -> None:
        async with SessionFactory() as other:
            await other.execute(update(Note).where(Note.id == note_id).values(patient_age=AGE_SET_MEANWHILE))
            await other.commit()

    assert await process_one(
        analysis_deps(harness, icd_catalog, _reviewer_meanwhile(changed_meanwhile)), get_settings()
    )

    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
    assert (note.status, note.patient_age) == ("ready", AGE_SET_MEANWHILE)


async def test_an_addendum_signed_while_the_model_read_is_what_the_note_is_placed_on(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_session(harness, await ask_provider(harness, practice.admin, note_id))
    [request] = await provider_requests(harness, provider)
    await _ask_again(note_id, "retry")

    async def sign() -> None:
        signed = await sign_answers(harness, provider, request["id"], ANSWER)
        assert signed.status_code == 200, signed.text

    assert await process_one(analysis_deps(harness, icd_catalog, _reviewer_meanwhile(sign)), get_settings())

    assert [row[1:] for row in await _analyses(note_id)] == [
        ("upload", "succeeded", None),
        ("retry", "superseded", READ_AGAIN_WHILE_READ),
        ("addendum", "queued", None),
    ]
    assert (await _note(note_id))[0] == "queued"

    reader = await read_next_note(harness, icd_catalog)

    assert await _current(note_id) == ("ready", "addendum", 3)
    assert ADDENDUM_LABEL in (reader.calls[0].note_text or "")


async def test_a_signing_waits_for_the_note_row_and_signs_against_the_note_it_then_finds(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_session(harness, await ask_provider(harness, practice.admin, note_id))
    [request] = await provider_requests(harness, provider)

    async with SessionFactory() as holder:
        await holder.execute(select(Note.id).where(Note.id == note_id).with_for_update())
        await holder.execute(update(Note).where(Note.id == note_id).values(service_date=MOVED_DAY))
        signing = asyncio.ensure_future(sign_answers(harness, provider, request["id"], ANSWER))
        await asyncio.sleep(HOLD_SECONDS)
        assert not signing.done()
        await holder.commit()
    signed = await promptly(signing)

    assert signed.status_code == 200, signed.text
    assert "for the visit of 24 Nov 2026:" in signed.json()["signed"][0]["addendum_text"]
