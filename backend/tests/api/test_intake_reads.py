from datetime import date

from sqlalchemy import select

from app.ai.errors import ModelUnavailable
from app.core.db import SessionFactory
from app.models import CodeSet, Note
from app.models.file_reads import FileRead
from tests.api.intake_helpers import DROPPED_PDF, NOTE_NAME, checksum, payers_by_checksum, poll, turn_on
from tests.api.payer_helpers import add_payer, set_usual_payer
from tests.builders import practice_with_provider
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel


async def test_intake_takes_a_payer_the_read_quotes_from_the_note_else_the_providers_usual_payer(harness):
    practice = await practice_with_provider(harness)
    medicare = await add_payer(harness, practice, "Medicare Part B", "medicare")
    aetna = await add_payer(harness, practice, "Aetna", "commercial")
    await set_usual_payer(harness, practice, medicare)
    assert (await turn_on(harness, practice)).status_code == 200
    folder = f"practices/{practice.id}/inbox/varga/2026-11-20/"
    named = text_pdf("Insurance: Aetna. Follow-up visit.")
    mentioned = text_pdf("Follow-up visit. Aetna card on file.")
    unquoted = text_pdf("Follow-up visit. Plan on file.")
    store = FakeListingStore()
    store.objects.update(
        {f"{folder}named.pdf": named, f"{folder}mentioned.pdf": mentioned, f"{folder}unquoted.pdf": unquoted}
    )
    model = FakeFileModel(
        {
            "named.pdf": {"payer": {"id": aetna, "quote": "Insurance: Aetna"}},
            "unquoted.pdf": {"payer": {"id": aetna, "quote": "Insurance: Aetna"}},
        }
    )

    assert await poll(store, model) == 3

    assert await payers_by_checksum(practice) == {
        checksum(named): aetna,
        checksum(mentioned): medicare,
        checksum(unquoted): medicare,
    }


async def test_intake_bills_a_code_written_in_the_file_name_and_not_one_only_on_the_page(harness):
    practice = await practice_with_provider(harness)
    assert (await turn_on(harness, practice)).status_code == 200
    folder = f"practices/{practice.id}/inbox/varga/2026-11-20/"
    named, unnamed = text_pdf("Follow-up visit. CPT coded: 99214"), text_pdf("Second visit. CPT coded: 99214")
    store = FakeListingStore()
    store.objects.update({f"{folder}99214 - Progress.pdf": named, f"{folder}Progress.pdf": unnamed})
    written = {"billedCodes": [{"code": "99214", "quote": "CPT coded: 99214"}]}
    model = FakeFileModel({"99214 - Progress.pdf": written, "Progress.pdf": written})

    assert await poll(store, model) == 2

    billed: dict[str, list[str]] = {}
    async with SessionFactory() as db:
        for note in (await db.scalars(select(Note).where(Note.practice_id == practice.id))).all():
            codes = await db.scalar(select(CodeSet.codes).where(CodeSet.note_id == note.id))
            billed[note.file_sha256] = [code["code"] for code in codes]
    assert billed == {checksum(named): ["99214"], checksum(unnamed): []}


async def test_only_files_the_inbox_places_are_read(harness):
    practice = await practice_with_provider(harness)
    assert (await turn_on(harness, practice)).status_code == 200
    inbox = f"practices/{practice.id}/inbox/"
    store = FakeListingStore()
    store.objects.update(
        {
            f"{inbox}varga/2026-11-20/{NOTE_NAME}": DROPPED_PDF,
            f"{inbox}unknown/2026-11-20/other.pdf": text_pdf("Another note."),
            f"{inbox}varga/2026-12-01/later.pdf": text_pdf("A later note."),
            f"{inbox}loose.pdf": text_pdf("A loose note."),
        }
    )
    model = FakeFileModel()

    assert await poll(store, model) == 1

    assert model.names == [NOTE_NAME]


async def test_without_a_file_reader_intake_keeps_the_note_with_no_code_patient_or_payer_read(harness):
    practice = await practice_with_provider(harness)
    medicare = await add_payer(harness, practice, "Medicare Part B", "medicare")
    await set_usual_payer(harness, practice, medicare)
    assert (await turn_on(harness, practice)).status_code == 200
    store = FakeListingStore()
    store.objects[f"practices/{practice.id}/inbox/varga/2026-11-20/{NOTE_NAME}"] = DROPPED_PDF

    assert await poll(store) == 1

    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
        billed = await db.scalar(select(CodeSet).where(CodeSet.note_id == note.id))
    assert (note.patient_name, note.payer, billed.codes) == (None, medicare, [])


async def test_a_failed_read_at_arrival_still_takes_the_note_placed_by_its_folder_with_no_code(harness):
    practice = await practice_with_provider(harness)
    assert (await turn_on(harness, practice)).status_code == 200
    store = FakeListingStore()
    store.objects[f"practices/{practice.id}/inbox/varga/2026-11-20/{NOTE_NAME}"] = DROPPED_PDF
    model = FakeFileModel({NOTE_NAME: ModelUnavailable("the model is busy")})

    assert await poll(store, model) == 1

    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
        billed = await db.scalar(select(CodeSet).where(CodeSet.note_id == note.id))
        reads = (await db.scalars(select(FileRead.id).where(FileRead.practice_id == practice.id))).all()
    assert (note.provider_id, note.service_date, note.patient_name, billed.codes) == (
        practice.provider_id,
        date(2026, 11, 20),
        None,
        [],
    )
    assert (model.names, reads) == ([NOTE_NAME], [])


async def test_intake_without_a_usual_payer_or_a_clear_page_one_leaves_the_payer_unknown(harness):
    practice = await practice_with_provider(harness)
    await add_payer(harness, practice, "Aetna", "commercial")
    assert (await turn_on(harness, practice)).status_code == 200
    store = FakeListingStore()
    store.objects[f"practices/{practice.id}/inbox/varga/2026-11-20/{NOTE_NAME}"] = DROPPED_PDF

    assert await poll(store) == 1

    assert await payers_by_checksum(practice) == {checksum(DROPPED_PDF): None}
