from __future__ import annotations

from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.models import Note
from tests.api.quality_helpers import matching_report, read_as, read_note
from tests.builders import Harness, Practice, practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT

SAME_DAY = "Seen twice that day: morning visit and an evening visit"
SAME_VISIT = ("coder", "same_visit", "Same visit as another note")


async def rescan(
    harness: Harness,
    icd_catalog,
    practice: Practice,
    patient: str | None,
    *,
    name: str = "scan-0042.pdf",
    report: ReviewReport | None = None,
) -> str:
    sent = await upload_note(harness, practice, file_name=name, body=f"{NOTE_TEXT} Scanned again as {name}.")
    assert (sent.status_code, sent.json()["accepted"]) == (200, [name])
    await read_next_note(harness, icd_catalog, read_as(report or matching_report(), patient))
    listing = await harness.client.get(f"/api/notes?batch_id={sent.json()['batch_id']}", headers=practice.admin)
    return listing.json()["items"][0]["id"]


async def one_visit_twice(
    harness: Harness, icd_catalog, report: ReviewReport | None = None
) -> tuple[Practice, str, str]:
    practice = await practice_with_provider(harness)
    first = await read_note(harness, practice, icd_catalog, 1, report or matching_report())
    second = await rescan(harness, icd_catalog, practice, "Marisol Reyes", report=report)
    return practice, first, second


async def placement(note_id: str) -> tuple[str | None, str | None, str | None]:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        return note.lane, note.lane_reason, note.headline


async def status_of(note_id: str) -> str:
    async with SessionFactory() as db:
        return (await db.get_one(Note, note_id)).status


async def separate(harness: Harness, practice: Practice, note_id: str, other: str, reason: str = SAME_DAY):
    path = f"/api/notes/{note_id}/separate-visits"
    return await harness.client.post(path, headers=practice.admin, json={"other_note_id": other, "reason": reason})
