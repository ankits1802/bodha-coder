from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from app.ai.errors import ModelUnavailable
from app.core.db import SessionFactory
from app.models import Activity
from app.services import email_intake
from app.services.email_intake import poll_email_intake
from app.services.email_intake_retries import FAILED, READ_TRIES, READ_WAIT
from tests.api.email_intake_helpers import NOTE_NAME, NOW, PLACED, arrive, mail, messages, reader, ready
from tests.fakes import FakeListingStore
from tests.file_fakes import FakeFileModel

TRY_AGAIN = "an email could not be taken in (RuntimeError); Bodha tries it again in 10 minutes"
LEFT_UNREAD = "an email could not be taken in after 6 tries (RuntimeError); Bodha left it unread"


class CountingStore(FakeListingStore):
    def __init__(self) -> None:
        super().__init__()
        self.puts: list[str] = []
        self.gets: list[str] = []

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        self.puts.append(key)
        await super().put(key, data, content_type=content_type)

    async def get(self, key: str) -> bytes:
        self.gets.append(key)
        return await super().get(key)


@dataclass
class BrokenFiling:
    calls: int = 0

    async def __call__(self, *_: object, **__: object) -> None:
        self.calls += 1
        raise RuntimeError("filing broke")


async def poll_at(store: FakeListingStore, model: FakeFileModel, now: datetime) -> int:
    async with SessionFactory() as db:
        return await poll_email_intake(db, store, now, fields=reader(model))


async def failures() -> list[tuple[str | None, str | None]]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(Activity.practice_id, Activity.detail).where(Activity.action == FAILED).order_by(Activity.created_at)
        )
        return [(practice_id, detail) for practice_id, detail in rows.all()]


def inbound(store: FakeListingStore) -> list[str]:
    return sorted(key for key in store.objects if key.startswith("ses-inbound/"))


async def test_a_mail_read_again_later_is_kept_once_under_the_seven_year_lock(harness, intake_domain):
    practice, address = await ready(harness)
    store = CountingStore()
    arrive(store, "m-busy", address, mail())
    raw = store.objects["ses-inbound/m-busy"]
    model = FakeFileModel({NOTE_NAME: ModelUnavailable("the model is busy")})

    assert await poll_at(store, model, NOW) == 1
    assert await poll_at(store, model, NOW + READ_WAIT / 2) == 1
    model.answers[NOTE_NAME] = PLACED
    assert await poll_at(store, model, NOW + READ_WAIT) == 1

    [row] = await messages(harness, practice)
    assert (row["outcome"], inbound(store)) == ("accepted", [])
    assert store.puts.count("ses-retained/m-busy") == 1
    assert store.objects["ses-retained/m-busy"] == raw


async def test_a_mail_that_keeps_failing_is_tried_six_times_ten_minutes_apart_then_left_unread(
    harness, intake_domain, monkeypatch
):
    practice, address = await ready(harness)
    store = CountingStore()
    arrive(store, "m-broken", address, mail())
    waiting = inbound(store)
    filing = BrokenFiling()
    monkeypatch.setattr(email_intake, "deliver_attachments", filing)
    model = FakeFileModel({NOTE_NAME: PLACED})

    assert await poll_at(store, model, NOW) == 0
    assert await poll_at(store, model, NOW + READ_WAIT / 2) == 0
    for later in range(1, READ_TRIES + 2):
        assert await poll_at(store, model, NOW + later * READ_WAIT) == 0

    assert filing.calls == READ_TRIES
    assert store.gets.count("ses-inbound/m-broken.json") == READ_TRIES
    assert store.puts == ["ses-retained/m-broken"]
    assert inbound(store) == waiting
    assert await messages(harness, practice) == []
    assert await failures() == [(None, TRY_AGAIN)] * (READ_TRIES - 1) + [(None, LEFT_UNREAD)]
