from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.adapters.sftp import RemoteFile, SftpTarget
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import ClearinghouseConnection
from app.services.ack_polling import poll_acknowledgments
from tests.acknowledgments import ack_999
from tests.api.claim_helpers import SFTP, billing_row, ok, ready_claim
from tests.builders import maintenance
from tests.fakes import FakeFileLink

pytestmark = pytest.mark.usefixtures("clearinghouse_key")
SEND = "/api/billing/claim-submissions"
REJECTION = "SUB123_999_0001.txt"
MB = 1024 * 1024


@dataclass
class ResponseFolder(FakeFileLink):
    files: dict[str, tuple[bytes, datetime]] = field(default_factory=dict)
    listed_sizes: dict[str, int] = field(default_factory=dict)
    batches: list[tuple[str, ...]] = field(default_factory=list)

    async def listing(self, target: SftpTarget, folder: str) -> list[RemoteFile]:
        return [RemoteFile(name, self._size(name), modified) for name, (_, modified) in self.files.items()]

    async def download(
        self, target: SftpTarget, folder: str, names: Sequence[str], *, limit: int
    ) -> list[tuple[str, bytes]]:
        self.batches.append(tuple(names))
        return [(name, self.files[name][0]) for name in names if self._size(name) <= limit]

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


async def test_a_response_that_arrived_before_a_settings_save_is_still_read(harness, icd_catalog):
    practice, note_id = await _sent(harness, icd_catalog)
    now = datetime.now(UTC)
    await _connected_since(practice, now - timedelta(days=10))
    saved = {**SFTP, "password": "n3w-pass-0002"}
    ok(await harness.client.put("/api/practice/clearinghouse", headers=practice.admin, json=saved))
    folder = ResponseFolder(
        files={
            "from-before-bodha.txt": (b"Weekly summary", now - timedelta(days=12)),
            REJECTION: (ack_999(1, accepted=False), now - timedelta(days=9)),
        }
    )

    assert await _poll(harness, folder, now) == 1

    assert folder.batches == [(REJECTION,)]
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

    assert folder.batches == [(REJECTION,)]
    assert (await billing_row(harness, practice, note_id))["claim"]["status"] == "rejected"
