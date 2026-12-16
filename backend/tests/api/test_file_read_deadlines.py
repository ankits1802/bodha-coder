from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from sqlalchemy import select

from app.ai.contracts import ModelReply
from app.ai.file_fields import requested_file
from app.api.wiring import request_deadline
from app.core.db import SessionFactory
from app.core.deadlines import Deadline
from app.main import app
from app.models import Note
from app.models.file_reads import FileRead
from tests.builders import FILE_NAME, practice_with_provider, upload_note
from tests.fakes import text_pdf
from tests.timing import SteppedClock, promptly

FAKE_MODEL = "fake-gemini"
NOTHING_READ = ["provider", "service_date", "place"]
STALLED = "stalled.pdf"
QUICK = "quick.pdf"
QUICK_ANSWER = {"patient": {"name": "Jonah Pike", "quote": "Patient: Jonah Pike"}}
READS_LOGGER = "bodha.file_reads"


@dataclass
class StalledFileModel:
    stalled: frozenset[str]
    names: list[str] = field(default_factory=list)

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        name = requested_file(prompt)["fileName"]
        self.names.append(name)
        if name in self.stalled:
            await asyncio.sleep(60)
        text = json.dumps(QUICK_ANSWER if name == QUICK else {})
        return ModelReply(text=text, model=FAKE_MODEL, input_tokens=3000, output_tokens=300)

    async def aclose(self) -> None:
        return None


@pytest.fixture
def clock() -> Iterator[SteppedClock]:
    stepped = SteppedClock()
    yield stepped
    app.dependency_overrides.pop(request_deadline, None)


def time_left(clock: SteppedClock, seconds: float) -> None:
    app.dependency_overrides[request_deadline] = lambda: Deadline(clock.now + seconds, clock)


def part(name: str, body: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text_pdf(body), "application/pdf"))


PARTS = [part(STALLED, "Follow up visit, blood pressure stable."), part(QUICK, "Patient: Jonah Pike. Follow up.")]


async def preview(harness, practice) -> list[dict[str, Any]]:
    response = await promptly(harness.client.post("/api/uploads/preview", headers=practice.admin, files=PARTS))
    assert response.status_code == 200, response.text
    return response.json()


async def read_names(practice_id: str) -> list[tuple[bool, int]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(FileRead).where(FileRead.practice_id == practice_id))
        return [(row.answer is not None, row.input_tokens) for row in rows.all()]


@pytest.mark.usefixtures("file_model")
async def test_a_read_still_running_when_the_request_time_is_up_is_left_unread_to_check_and_asked_again_later(
    harness, clock
):
    practice = await practice_with_provider(harness)
    stalled = StalledFileModel(frozenset({STALLED}))
    app.state.file_model = stalled
    time_left(clock, 0.2)

    rows = await preview(harness, practice)

    assert [(row["patient_name"], row["to_check"]) for row in rows] == [
        (None, NOTHING_READ),
        ("Jonah Pike", NOTHING_READ),
    ]
    assert await read_names(practice.id) == [(True, 3000)]
    app.state.file_model = StalledFileModel(frozenset())
    app.dependency_overrides.pop(request_deadline)
    await preview(harness, practice)
    assert app.state.file_model.names == [STALLED]


async def test_files_whose_reads_do_not_fit_in_the_request_time_are_not_sent(harness, file_model, clock):
    practice = await practice_with_provider(harness)
    time_left(clock, -1)

    rows = await preview(harness, practice)

    assert [row["to_check"] for row in rows] == [NOTHING_READ, NOTHING_READ]
    assert (file_model.names, await read_names(practice.id)) == ([], [])


async def test_an_upload_out_of_time_for_reading_still_takes_the_note_with_its_fields_left_to_the_coder(
    harness, file_model, clock
):
    practice = await practice_with_provider(harness)
    file_model.answers[FILE_NAME] = {"patient": {"name": "Marisol Reyes", "quote": "REYES MARISOL"}}
    time_left(clock, -1)

    uploaded = await promptly(upload_note(harness, practice))

    assert uploaded.status_code == 200, uploaded.text
    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
    assert (note.patient_name, file_model.names) == (None, [])


async def test_an_unexpected_failure_reading_one_file_leaves_only_that_file_unread_and_logs_no_note_text(
    harness, file_model, caplog
):
    caplog.set_level(logging.WARNING, logger=READS_LOGGER)
    practice = await practice_with_provider(harness)
    file_model.answers.update({STALLED: RuntimeError("Patient: Jonah Pike"), QUICK: QUICK_ANSWER})

    rows = await preview(harness, practice)

    assert [row["patient_name"] for row in rows] == [None, "Jonah Pike"]
    logged = [record.getMessage() for record in caplog.records if record.name == READS_LOGGER]
    assert logged == ["a file's fields were not read (RuntimeError)"]
    assert await read_names(practice.id) == [(True, 3000)]
    file_model.answers[STALLED] = {}
    await preview(harness, practice)
    assert file_model.names == [STALLED, QUICK, STALLED]


async def test_a_model_name_change_reads_each_file_again_under_the_new_model(harness, file_model, monkeypatch):
    practice = await practice_with_provider(harness)
    await preview(harness, practice)
    monkeypatch.setattr("app.api.wiring.file_reader_model", lambda settings: "another-model")

    await preview(harness, practice)

    assert sorted(file_model.names) == sorted([STALLED, QUICK, STALLED, QUICK])
