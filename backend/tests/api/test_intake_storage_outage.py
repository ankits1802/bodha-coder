from __future__ import annotations

import pytest
from sqlalchemy import select

from app.adapters.object_store import StoreUnavailable
from app.core.db import SessionFactory
from app.models import Note
from app.services.email_intake import poll_email_intake
from app.services.email_intake_retries import READ_WAIT
from tests.api import intake_helpers
from tests.api.ehr_helpers import NOW as EHR_NOW
from tests.api.ehr_helpers import connected, documents, one_note, pull_again, runs
from tests.api.email_intake_helpers import NOTE_NAME, NOW, PAGE_ONE, PLACED, arrive, mail, messages, reader, ready
from tests.builders import practice_with_provider
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel

SECOND_NAME = "second.pdf"
SECOND_PAGE = text_pdf("Elena Varga MD NPI 1234567893 Date of service 2026-11-20 Hypertension at goal")


class OutageAfter(FakeListingStore):
    def __init__(self, documents_kept: int) -> None:
        super().__init__()
        self.room: int | None = documents_kept

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        if "/notes/" in key and self.room is not None:
            if self.room == 0:
                raise StoreUnavailable("file storage did not answer")
            self.room -= 1
        await super().put(key, data, content_type=content_type)


async def _notes() -> list[Note]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(Note))).all())


async def test_a_mail_whose_second_file_could_not_be_stored_is_taken_in_whole_later(harness, intake_domain):
    practice, address = await ready(harness)
    store = OutageAfter(1)
    arrive(store, "m-outage", address, mail(files=((PAGE_ONE, NOTE_NAME), (SECOND_PAGE, SECOND_NAME))))
    model = FakeFileModel({NOTE_NAME: PLACED, SECOND_NAME: PLACED})

    async with SessionFactory() as db:
        assert await poll_email_intake(db, store, NOW, fields=reader(model)) == 0
    assert (await _notes(), await messages(harness, practice)) == ([], [])
    assert "ses-inbound/m-outage" in store.objects

    store.room = None
    async with SessionFactory() as db:
        assert await poll_email_intake(db, store, NOW + READ_WAIT, fields=reader(model)) == 1
    [row] = await messages(harness, practice)
    assert (row["outcome"], len(await _notes())) == ("accepted", 2)


async def test_a_dropped_file_that_could_not_be_stored_stays_in_the_inbox_for_the_next_poll(harness):
    practice = await practice_with_provider(harness)
    assert (await intake_helpers.turn_on(harness, practice)).status_code == 200
    inbox = f"practices/{practice.id}/inbox/"
    store = OutageAfter(1)
    for name in ("one", "two"):
        store.objects[f"{inbox}varga/2026-11-20/{name}.pdf"] = text_pdf(f"Follow-up visit {name}.")

    with pytest.raises(StoreUnavailable):
        await intake_helpers.poll(store)
    assert await _notes() == []
    assert not [key for key in store.objects if key.startswith((f"{inbox}rejected/", f"{inbox}processed/"))]

    store.room = None
    assert await intake_helpers.poll(store) == 2


async def test_one_practices_intake_failing_never_stops_the_next(harness):
    first = await practice_with_provider(harness)
    second = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    store = FakeListingStore()
    kept_get = store.get
    for practice in (first, second):
        assert (await intake_helpers.turn_on(harness, practice)).status_code == 200
        name = f"practices/{practice.id}/inbox/varga/2026-11-20/note.pdf"
        store.objects[name] = text_pdf("Follow-up visit for diabetes.")

    async def get(key: str) -> bytes:
        if first.id in key:
            raise OSError("this file cannot be read")
        return await kept_get(key)

    store.get = get

    with pytest.raises(OSError):
        await intake_helpers.poll(store)

    assert [note.practice_id for note in await _notes()] == [second.id]


async def test_an_ehr_document_that_could_not_be_stored_is_not_recorded_and_is_taken_by_the_next_run(
    harness, ehr, monkeypatch
):
    practice = await connected(harness)
    one_note(ehr)

    async def unavailable(*_: object, **__: object) -> None:
        raise StoreUnavailable("file storage did not answer")

    with monkeypatch.context() as outage:
        outage.setattr(harness.store, "put", unavailable)
        with pytest.raises(StoreUnavailable):
            await pull_again(harness, practice, EHR_NOW)
    assert (await documents(harness, practice), await _notes()) == ([], [])
    assert [run["outcome"] for run in await runs(harness, practice)] == ["failed"]

    assert await pull_again(harness, practice, EHR_NOW) == 1
