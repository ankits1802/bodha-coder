from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.adapters.object_store import StoreUnavailable
from app.adapters.sftp import RemoteFile
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import ClaimAck, ClearinghouseConnection
from app.services import ack_polling, claim_acks
from app.services.ack_polling import poll_acknowledgments
from tests.acknowledgments import ack_999
from tests.api.claim_helpers import SFTP, billing_row, ok, ready_claim
from tests.builders import maintenance, practice_with_provider
from tests.fake_file_link import FakeFileLink

pytestmark = pytest.mark.usefixtures("clearinghouse_key")
SEND = "/api/billing/claim-submissions"
SETTINGS = "/api/practice/clearinghouse"
REJECTION = "SUB123_999_0001.txt"
MB = 1024 * 1024


@dataclass
class ResponseFolder(FakeFileLink):
    files: dict[str, tuple[bytes, datetime]] = field(default_factory=dict)
    listed_sizes: dict[str, int] = field(default_factory=dict)
    reads: list[str] = field(default_factory=list)
    broken_listings: int = 0

    async def listing(self) -> list[RemoteFile]:
        if self.broken_listings:
            self.broken_listings -= 1
            raise RuntimeError("the server sent a listing that could not be decoded")
        return [RemoteFile(name, self._size(name), modified) for name, (_, modified) in self.files.items()]

    async def read(self, name: str, *, limit: int) -> bytes | None:
        self.reads.append(name)
        data = self.files[name][0]
        return data if len(data) <= limit else None

    def _size(self, name: str) -> int:
        return self.listed_sizes.get(name, len(self.files[name][0]))


async def _sent(harness, icd_catalog):
    practice, note_id = await ready_claim(harness, icd_catalog)
    ok(await harness.client.post(SEND, headers=practice.admin, json={}))
    return practice, note_id


async def _connected_since(practice, moment: datetime) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(
            update(ClearinghouseConnection)
            .where(ClearinghouseConnection.practice_id == practice.id)
            .values(created_at=moment)
        )
        await db.commit()


async def _poll(harness, folder: ResponseFolder, now: datetime) -> int:
    async with SessionFactory() as db:
        return await poll_acknowledgments(db, harness.store, folder, now)


async def _connection(harness, practice) -> dict:
    return ok(await harness.client.get(SETTINGS, headers=practice.admin))["connection"]


async def test_a_response_that_arrived_before_a_settings_save_is_still_read(harness, icd_catalog):
    practice, note_id = await _sent(harness, icd_catalog)
    now = datetime.now(UTC)
    await _connected_since(practice, now - timedelta(days=10))
    saved = {**SFTP, "password": "n3w-pass-0002"}
    ok(await harness.client.put(SETTINGS, headers=practice.admin, json=saved))
    folder = ResponseFolder(
        files={
            "from-before-bodha.txt": (b"Weekly summary", now - timedelta(days=12)),
            REJECTION: (ack_999(1, accepted=False), now - timedelta(days=9)),
        }
    )

    assert await _poll(harness, folder, now) == 1

    assert folder.reads == [REJECTION]
    assert (await billing_row(harness, practice, note_id))["claim"]["status"] == "rejected"


async def test_a_file_too_large_to_fetch_never_holds_up_the_responses_after_it(harness, icd_catalog):
    practice, note_id = await _sent(harness, icd_catalog)
    now = datetime.now(UTC)
    folder = ResponseFolder(
        files={
            "report.txt": (b"Weekly summary", now - timedelta(minutes=30)),
            REJECTION: (ack_999(1, accepted=False), now - timedelta(minutes=10)),
        },
        listed_sizes={"report.txt": (get_settings().max_upload_mb + 5) * MB},
    )

    assert await _poll(harness, folder, now) == 1
    assert await _poll(harness, folder, now) == 0

    assert folder.reads == [REJECTION]
    assert (await billing_row(harness, practice, note_id))["claim"]["status"] == "rejected"
    limit_mb = get_settings().max_upload_mb
    assert (await _connection(harness, practice))["poll_error"] == f"1 response file over the {limit_mb} MB limit"


async def test_a_poll_reads_up_to_its_byte_budget_and_leaves_the_rest_for_the_next_poll(harness, monkeypatch):
    practice = await practice_with_provider(harness)
    ok(await harness.client.put(SETTINGS, headers=practice.admin, json=SFTP))
    monkeypatch.setattr(ack_polling, "MAX_BYTES_PER_POLL", 100)
    now = datetime.now(UTC)
    folder = ResponseFolder(
        files={
            name: ((name * 60).encode(), now - timedelta(minutes=age)) for name, age in (("a", 3), ("b", 2), ("c", 1))
        }
    )

    assert [await _poll(harness, folder, now) for _ in range(4)] == [1, 1, 1, 0]

    assert folder.reads == ["a", "b", "c"]


async def test_each_poll_records_its_outcome_on_the_connection(harness):
    practice = await practice_with_provider(harness)
    ok(await harness.client.put(SETTINGS, headers=practice.admin, json=SFTP))
    now = datetime.now(UTC)
    folder = ResponseFolder(refusal="the clearinghouse refused the user name, password or key")

    assert await _poll(harness, folder, now) == 0
    shown = await _connection(harness, practice)
    assert (shown["polled_at"], shown["poll_error"]) == (now.isoformat(), folder.refusal)

    folder.refusal = None
    later = now + timedelta(minutes=10)
    assert await _poll(harness, folder, later) == 0
    shown = await _connection(harness, practice)
    assert (shown["polled_at"], shown["poll_error"]) == (later.isoformat(), None)


async def test_one_connection_failing_in_an_unexpected_way_never_stops_the_next(harness):
    first = await practice_with_provider(harness)
    second = await practice_with_provider(harness, name="Riverside", admin_email="admin@riverside.example.com")
    for practice in (first, second):
        ok(await harness.client.put(SETTINGS, headers=practice.admin, json=SFTP))
    now = datetime.now(UTC)
    folder = ResponseFolder(files={"report.txt": (b"Weekly summary", now)}, broken_listings=1)

    assert await _poll(harness, folder, now) == 1

    errors = sorted([(await _connection(harness, practice))["poll_error"] or "" for practice in (first, second)])
    assert errors == ["", "the responses could not be checked"]


async def test_a_999_whose_control_number_no_claim_file_can_carry_is_kept_unlinked(harness, icd_catalog):
    practice, note_id = await _sent(harness, icd_catalog)
    now = datetime.now(UTC)
    folder = ResponseFolder(files={"999.txt": (ack_999(9999999999, accepted=False), now)})

    assert await _poll(harness, folder, now) == 1

    assert (await billing_row(harness, practice, note_id, show="exported"))["claim"]["status"] == "sent"
    async with SessionFactory() as db:
        acks = list(await db.scalars(select(ClaimAck).where(ClaimAck.practice_id == practice.id)))
    assert [(ack.outcome, ack.submission_id) for ack in acks] == [("rejected", None)]


async def test_a_response_waits_out_a_storage_outage_however_many_polls_it_lasts(harness, icd_catalog, monkeypatch):
    practice, note_id = await _sent(harness, icd_catalog)
    now = datetime.now(UTC)
    folder = ResponseFolder(files={REJECTION: (ack_999(1, accepted=False), now)})

    async def unavailable(*_: object, **__: object) -> None:
        raise StoreUnavailable("file storage did not answer")

    with monkeypatch.context() as outage:
        outage.setattr(harness.store, "put", unavailable)
        assert [await _poll(harness, folder, now) for _ in range(5)] == [0] * 5

    assert await _poll(harness, folder, now) == 1
    assert (await billing_row(harness, practice, note_id))["claim"]["status"] == "rejected"


async def test_a_response_that_fails_to_read_is_tried_three_times_then_set_aside_with_nothing_stored(
    harness, icd_catalog, monkeypatch
):
    async def failing(*_: object) -> None:
        raise RuntimeError("the response could not be recorded")

    practice, note_id = await _sent(harness, icd_catalog)
    monkeypatch.setattr(claim_acks, "_record_999", failing)
    now = datetime.now(UTC)
    folder = ResponseFolder(files={REJECTION: (ack_999(1, accepted=False), now)})

    assert [await _poll(harness, folder, now) for _ in range(4)] == [0, 0, 0, 0]

    assert folder.reads == [REJECTION] * 3
    assert not [key for key in harness.store.objects if "/claim-acks/" in key]
    assert (await _connection(harness, practice))["poll_error"] == "1 response file could not be read"
    assert (await billing_row(harness, practice, note_id, show="exported"))["claim"]["status"] == "sent"
