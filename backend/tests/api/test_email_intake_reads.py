import hashlib

from sqlalchemy import select

from app.ai.errors import ModelRequestRejected
from app.core.db import SessionFactory
from app.models import Note
from app.models.file_reads import FileRead
from app.services.email_intake_files import NO_PROVIDER, NO_SERVICE_DATE
from tests.api.email_intake_helpers import NOTE_NAME, PAGE_ONE, PLACED, arrive, mail, messages, poll, ready, seen
from tests.api.payer_helpers import add_payer, set_usual_payer
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel


async def refusal(harness, store: FakeListingStore, model: FakeFileModel, practice) -> str | None:
    assert await poll(store, model) == 1
    [row] = await messages(harness, practice)
    assert (row["outcome"], row["accepted_files"]) == ("refused", 0)
    [file] = row["files"]
    return file["reason"]


async def kept_reads(practice_id: str) -> list[tuple[int, int, bool]]:
    async with SessionFactory() as db:
        rows = (await db.scalars(select(FileRead).where(FileRead.practice_id == practice_id))).all()
    return [(row.input_tokens, row.output_tokens, row.answer is None) for row in rows]


async def test_a_file_the_model_could_not_read_is_refused_for_want_of_a_provider(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    arrive(store, "m-failed", address, mail())
    model = FakeFileModel({NOTE_NAME: ModelRequestRejected("the request was refused")})

    assert await refusal(harness, store, model, practice) == NO_PROVIDER
    assert await kept_reads(practice.id) == []


async def test_a_reply_that_is_not_an_answer_is_refused_and_its_cost_is_kept(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    arrive(store, "m-garbled", address, mail())

    assert await refusal(harness, store, FakeFileModel({NOTE_NAME: "not json"}), practice) == NO_PROVIDER
    assert await kept_reads(practice.id) == [(3000, 300, True)]


async def test_a_provider_the_read_names_without_quoting_page_one_is_not_enough_to_place_the_file(
    harness, intake_domain
):
    practice, address = await ready(harness)
    store = FakeListingStore()
    arrive(store, "m-unquoted", address, mail())
    unquoted = {**PLACED, "provider": {"id": practice.provider_id, "name": "Elena Varga", "quote": "Dr Varga signed"}}

    assert await refusal(harness, store, FakeFileModel({NOTE_NAME: unquoted}), practice) == NO_PROVIDER


async def test_a_service_date_after_today_is_refused_even_when_page_one_shows_it(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    later = text_pdf("Elena Varga MD NPI 1234567893 Date of service 2026-11-30 Follow-up of diabetes")
    arrive(store, "m-later", address, mail(files=((later, NOTE_NAME),)))
    model = FakeFileModel({NOTE_NAME: seen("2026-11-30")})

    assert await refusal(harness, store, model, practice) == NO_SERVICE_DATE


async def test_mailed_notes_take_a_payer_the_read_quotes_else_the_providers_usual_payer(harness, intake_domain):
    practice, address = await ready(harness)
    medicare = await add_payer(harness, practice, "Medicare Part B", "medicare")
    aetna = await add_payer(harness, practice, "Aetna", "commercial")
    await set_usual_payer(harness, practice, medicare)
    insured = text_pdf("Elena Varga MD NPI 1234567893 Date of service 2026-11-20 Insurance: Aetna PPO")
    store = FakeListingStore()
    arrive(store, "m-payers", address, mail(files=((insured, "insured.pdf"), (PAGE_ONE, NOTE_NAME))))
    model = FakeFileModel(
        {
            "insured.pdf": seen(payer={"id": aetna, "quote": "Insurance: Aetna PPO"}),
            NOTE_NAME: seen(payer={"id": aetna, "quote": "Insurance: Aetna PPO"}),
        }
    )

    assert await poll(store, model) == 1

    async with SessionFactory() as db:
        notes = (await db.scalars(select(Note).where(Note.practice_id == practice.id))).all()
    by_checksum = {note.file_sha256: note.payer for note in notes}
    assert by_checksum == {hashlib.sha256(insured).hexdigest(): aetna, hashlib.sha256(PAGE_ONE).hexdigest(): medicare}
