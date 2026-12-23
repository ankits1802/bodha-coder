from __future__ import annotations

import logging

import pytest
from sqlalchemy import select

from app.adapters.fake_ocr import FakePageReader
from app.adapters.file_readers import file_reader_model
from app.ai.errors import ModelRequestRejected, ModelUnavailable
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import PriceBook
from app.main import app
from app.models import Note, SourceFile
from app.services.ehr_documents import NOTE_NAME as EHR_NOTE_NAME
from app.services.ehr_pull import poll_ehr_connections
from app.services.file_reads import FILE_READ_REFUSED, FieldReader
from app.services.intake import poll_intake
from tests.api import ehr_helpers, email_intake_helpers, intake_helpers
from tests.builders import practice_with_provider, reviewed_note
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel
from tests.scans import SCAN_LINES, scanned_pdf
from tests.sources import ANA, ANA_NEXT, BEN, CLINIC_PDF, pages_pdf, split, split_next
from tests.sources import hold as hold_file

FILE = "clinic day.pdf"
REFUSED = ModelRequestRejected("Gemini rejected generate_content (HTTP 400).", status=400)
BUSY = ModelUnavailable("the model is busy")
LONG_PAGE = "Follow-up of hypertension, stable on lisinopril. " * 40


async def _held(practice_id: str) -> list[tuple[str, int]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(SourceFile).where(SourceFile.practice_id == practice_id))
        return [(row.channel, row.pages) for row in rows.all()]


async def _notes(practice_id: str) -> int:
    async with SessionFactory() as db:
        return len((await db.scalars(select(Note.id).where(Note.practice_id == practice_id))).all())


async def _folder(harness, data: bytes):
    practice = await practice_with_provider(harness)
    assert (await intake_helpers.turn_on(harness, practice)).status_code == 200
    store = FakeListingStore()
    store.objects[f"practices/{practice.id}/inbox/varga/2026-11-20/{FILE}"] = data
    return practice, store


async def test_a_file_of_many_pages_in_a_folder_waits_when_gemini_refused_to_read_it(harness, caplog):
    practice, store = await _folder(harness, CLINIC_PDF)

    with caplog.at_level(logging.ERROR, logger="bodha.file_reads"):
        assert await intake_helpers.poll(store, FakeFileModel({FILE: REFUSED})) == 0

    assert (await _held(practice.id), await _notes(practice.id)) == ([("folder", 4)], 0)
    assert [record.getMessage().startswith(FILE_READ_REFUSED) for record in caplog.records] == [True]


async def test_a_file_of_one_page_in_a_folder_is_a_note_when_gemini_refused_to_read_it(harness):
    practice, store = await _folder(harness, text_pdf(ANA))

    assert await intake_helpers.poll(store, FakeFileModel({FILE: REFUSED})) == 1

    assert (await _held(practice.id), await _notes(practice.id)) == ([], 1)


@pytest.mark.parametrize("answer", [{"notes": "unsure"}, {"notes": ""}])
async def test_a_file_of_many_pages_waits_unless_the_reader_says_it_holds_one_note(harness, answer):
    practice, store = await _folder(harness, CLINIC_PDF)

    assert await intake_helpers.poll(store, FakeFileModel({FILE: answer})) == 0

    assert await _held(practice.id) == [("folder", 4)]


async def test_a_file_too_long_to_be_read_whole_waits_though_the_reader_saw_one_note(harness):
    practice, store = await _folder(harness, pages_pdf([LONG_PAGE] * 20))

    assert await intake_helpers.poll(store, FakeFileModel({FILE: {"notes": "one"}})) == 0

    assert await _held(practice.id) == [("folder", 20)]


async def test_the_reader_is_shown_the_words_of_a_scan_that_came_in_a_folder(harness):
    practice, store = await _folder(harness, scanned_pdf([None, None]))
    settings, model = get_settings(), FakeFileModel({FILE: {"notes": "one"}})
    fields = FieldReader(
        model, PriceBook(settings.model_prices), file_reader_model(settings), FakePageReader(SCAN_LINES)
    )

    async with SessionFactory() as db:
        assert await poll_intake(db, store, intake_helpers.NOW, fields=fields) == 1

    assert "150/90" in str(model.asked)
    assert await _held(practice.id) == []


async def test_a_mailed_file_of_many_pages_waits_when_gemini_refused_to_read_it(harness, intake_domain):
    practice, address = await email_intake_helpers.ready(harness)
    store = FakeListingStore()
    email_intake_helpers.arrive(store, "m-1", address, email_intake_helpers.mail(files=((CLINIC_PDF, FILE),)))

    await email_intake_helpers.poll(store, FakeFileModel({FILE: REFUSED}))

    assert (await _held(practice.id), await _notes(practice.id)) == ([("email", 4)], 0)


@pytest.mark.parametrize("failure", [REFUSED, BUSY])
async def test_a_chart_document_of_many_pages_waits_when_it_was_not_read(harness, ehr, failure):
    practice = await ehr_helpers.connected(harness)
    ehr_helpers.one_note(ehr)
    ehr.binaries["Binary/b1"] = (CLINIC_PDF, "application/pdf")
    fields = email_intake_helpers.reader(FakeFileModel({EHR_NOTE_NAME: failure}))

    async with SessionFactory() as db:
        await poll_ehr_connections(db, harness.store, app.state.outbound, ehr_helpers.NOW, fields=fields)

    assert (await _held(practice.id), await _notes(practice.id)) == ([("ehr", 4)], 0)


async def test_a_note_is_not_replaced_by_a_file_of_many_pages_that_was_not_read(harness, icd_catalog, file_model):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    file_model.answers[FILE] = BUSY

    refused = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": (FILE, CLINIC_PDF, "application/pdf")},
    )

    assert refused.status_code == 503, refused.text
    assert refused.json()["message"] == f"{FILE} could not be checked for several notes; try again"


async def test_a_file_whose_original_is_gone_is_marked_failed_and_the_next_file_is_split(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    sources = []
    for data in (CLINIC_PDF, pages_pdf([ANA, ANA_NEXT, BEN])):
        held = await hold_file(harness, practice.admin, data=data)
        assert await split_next(harness, icd_catalog) is True
        source = (await harness.client.get(f"/api/sources/{held.json()['id']}", headers=practice.admin)).json()
        assert (await split(harness, practice.admin, source, [[1, 2], [3]])).status_code == 200
        sources.append(source["id"])
    for key in [key for key in harness.store.objects if sources[0] in key]:
        del harness.store.objects[key]

    assert await split_next(harness, icd_catalog) is True
    assert await split_next(harness, icd_catalog) is True

    listed = (await harness.client.get("/api/sources", headers=practice.admin)).json()
    assert {row["id"]: row["state"] for row in listed} == {sources[0]: "failed", sources[1]: "placing"}
