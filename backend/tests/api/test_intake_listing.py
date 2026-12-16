from __future__ import annotations

from app.services.intake_inbox import LAYOUT
from tests.api.intake_helpers import DROPPED_PDF, NOTE_NAME, checksum, poll, turn_on
from tests.builders import practice_with_provider
from tests.fakes import FakeListingStore


class ListingWatch(FakeListingStore):
    def __init__(self) -> None:
        super().__init__()
        self.listed: list[str] = []

    async def list_keys(self, prefix: str) -> list[str]:
        self.listed.append(prefix)
        return await super().list_keys(prefix)


async def test_a_poll_lists_the_folders_files_arrive_in_and_never_what_intake_kept_or_rejected_before(harness):
    practice = await practice_with_provider(harness)
    assert (await turn_on(harness, practice)).status_code == 200
    inbox = f"practices/{practice.id}/inbox/"
    history = {
        f"{inbox}processed/2026-11-19/{checksum(b'kept')}.pdf": b"kept",
        f"{inbox}rejected/2026-11-19/{checksum(b'refused')}.pdf": b"refused",
    }
    store = ListingWatch()
    store.objects.update(
        {**history, f"{inbox}varga/2026-11-20/{NOTE_NAME}": DROPPED_PDF, f"{inbox}loose.pdf": b"loose"}
    )

    assert await poll(store) == 1

    assert store.listed == [f"{inbox}varga/"]
    assert {key: store.objects[key] for key in history} == history
    handled = (f"{inbox}processed/", f"{inbox}rejected/")
    assert [key for key in store.objects if key.startswith(inbox) and not key.startswith(handled)] == []
    reasons = [data.decode() for key, data in store.objects.items() if key.endswith(".reason.txt")]
    assert [f"reason: {LAYOUT}" in reason for reason in reasons] == [True]
