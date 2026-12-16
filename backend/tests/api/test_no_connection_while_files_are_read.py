from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
from httpx import Response
from sqlalchemy import func, select, text, update

from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import PageLines
from app.ai.contracts import ModelReply
from app.ai.errors import ModelUnavailable
from app.core.db import SessionFactory, engine
from app.main import app
from app.models import Note, utcnow
from app.models.file_reads import FileRead
from app.models.quality import AUDIT_CLOSED, AuditProject
from app.services.analysis import claim_next, run_analysis
from app.services.audit_projects import CLOSED_PROJECT
from app.services.upload_runs import NOT_THIS_UPLOAD
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.builders import (
    BILLED,
    FILE_NAME,
    SERVICE_DAY,
    Harness,
    Practice,
    analysis_deps,
    marisol_report,
    practice_with_provider,
    upload_note,
)
from tests.fakes import NOTE_TEXT, ScriptedReviewer, text_pdf
from tests.scans import scanned_pdf

FAKE_MODEL = "fake-gemini"
RUN = "0c5f3e2a-8d41-4b6e-9a27-3e1d5c7b9f04"
READ = (3000, 300, True)


@dataclass
class WatchedFileModel:
    look: Callable[[], object]
    during: Callable[[], Awaitable[object]] | None = None
    seen: list[object] = field(default_factory=list)

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        self.seen.append(self.look())
        if self.during is not None:
            await self.during()
        return ModelReply(text="{}", model=FAKE_MODEL, input_tokens=3000, output_tokens=300)

    async def aclose(self) -> None:
        return None


class WatchedPageReader(FakePageReader):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[int] = []

    async def read_page(self, page_pdf: bytes) -> PageLines:
        self.seen.append(engine.pool.checkedout())
        return await super().read_page(page_pdf)


def part(name: str, pdf: bytes) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, pdf, "application/pdf"))


async def send(harness: Harness, practice: Practice, *, pdf: bytes | None = None, run: str | None = None) -> Response:
    form = {
        "provider_id": practice.provider_id,
        "service_date": SERVICE_DAY,
        "place_code": "11",
        "visit_type": "Established patient",
        "details": json.dumps([{"billed": BILLED}]),
    }
    return await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data=form | ({"upload_run": run} if run else {}),
        files=[part(FILE_NAME, pdf or text_pdf(NOTE_TEXT))],
    )


async def spend(practice_id: str) -> list[tuple[int, int, bool]]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(FileRead).where(FileRead.practice_id == practice_id).order_by(FileRead.created_at, FileRead.id)
        )
        return [(row.input_tokens, row.output_tokens, row.answer is not None) for row in rows.all()]


async def notes_of(practice_id: str) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count()).select_from(Note).where(Note.practice_id == practice_id)) or 0


@pytest.mark.usefixtures("file_model")
async def test_a_preview_holds_no_connection_while_its_pages_are_scanned_or_its_files_read(harness):
    practice = await practice_with_provider(harness)
    idle = engine.pool.checkedout()
    model, scanner = WatchedFileModel(engine.pool.checkedout), WatchedPageReader()
    app.state.file_model, app.state.page_reader = model, scanner
    parts = [part("scan.pdf", scanned_pdf([None])), part("visit.pdf", text_pdf(NOTE_TEXT))]

    previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)

    assert previewed.status_code == 200, previewed.text
    assert (scanner.seen, model.seen) == ([idle], [idle, idle])
    assert await spend(practice.id) == [READ, READ]


@pytest.mark.usefixtures("file_model")
async def test_an_upload_holds_no_connection_while_its_files_are_read(harness):
    practice = await practice_with_provider(harness)
    idle = engine.pool.checkedout()
    model = WatchedFileModel(engine.pool.checkedout)
    app.state.file_model = model

    uploaded = await upload_note(harness, practice)

    assert (uploaded.status_code, model.seen) == (200, [idle])
    assert await spend(practice.id) == [READ]


async def test_an_upload_refused_after_its_files_were_read_keeps_what_the_reads_cost(harness, file_model):
    practice = await practice_with_provider(harness)

    refused = await upload_note(harness, practice, billed="9921")
    kept = await spend(practice.id)
    uploaded = await upload_note(harness, practice)

    assert (refused.status_code, refused.json()["message"]) == (422, f"{FILE_NAME}: not valid codes: 9921")
    assert (kept, uploaded.status_code) == ([READ], 200)
    assert file_model.names == [FILE_NAME]
    assert (await spend(practice.id), await notes_of(practice.id)) == ([READ], 1)


async def test_a_run_another_practice_opened_is_refused_before_any_file_is_read(harness, file_model):
    lakeside = await practice_with_provider(harness)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")

    opened = await send(harness, lakeside, run=RUN)
    refused = await send(harness, harbor, run=RUN)

    assert (opened.status_code, refused.status_code, refused.json()["message"]) == (200, 422, NOT_THIS_UPLOAD)
    assert file_model.names == [FILE_NAME]
    assert (await spend(harbor.id), await notes_of(harbor.id)) == ([], 0)


@pytest.mark.usefixtures("file_model")
async def test_an_upload_into_a_project_closed_while_its_files_were_read_is_refused_and_keeps_the_spend(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    async def close() -> None:
        async with SessionFactory() as other:
            await other.execute(text("SET LOCAL lock_timeout = '1s'"))
            closing = update(AuditProject).where(AuditProject.id == project)
            await other.execute(closing.values(status=AUDIT_CLOSED, closed_at=utcnow()))
            await other.commit()

    idle = engine.pool.checkedout()
    model = WatchedFileModel(engine.pool.checkedout, close)
    app.state.file_model = model

    refused = await upload_into(harness, practice, project, {file_for(1): "99213"})

    assert (refused.status_code, refused.json()["error"], refused.json()["message"]) == (
        409,
        "project_closed",
        CLOSED_PROJECT,
    )
    assert model.seen == [idle]
    assert (await spend(practice.id), await notes_of(practice.id)) == ([READ], 0)


@pytest.mark.parametrize(
    ("pdf", "transcribed"), [(text_pdf(NOTE_TEXT), None), (scanned_pdf([None]), NOTE_TEXT)], ids=["text", "scan"]
)
async def test_a_note_read_holds_no_transaction_or_connection_while_its_fields_are_read(
    harness, icd_catalog, file_model, pdf, transcribed
):
    practice = await practice_with_provider(harness)
    file_model.answers[FILE_NAME] = ModelUnavailable("the model is busy")
    assert (await send(harness, practice, pdf=pdf)).status_code == 200
    reviewer = ScriptedReviewer(marisol_report().model_copy(update={"extracted_text": transcribed}))
    idle = engine.pool.checkedout()

    async with SessionFactory() as db:
        claimed = await claim_next(db)
        model = WatchedFileModel(lambda: (db.in_transaction(), engine.pool.checkedout()))
        await run_analysis(db, claimed, analysis_deps(harness, icd_catalog, reviewer, fields=model))

    assert model.seen == [(False, idle)]
    assert await spend(practice.id) == [READ]
