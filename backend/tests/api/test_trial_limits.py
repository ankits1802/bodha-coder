from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select, update

from app.core.db import SessionFactory
from app.models import Note, Practice, utcnow
from app.models.file_reads import FileRead
from app.services import trial_limits
from app.services.trial_limits import TRIAL_FULL
from tests.api.ehr_helpers import NOW, connected, one_note, pull_again, runs
from tests.builders import practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf


async def _on(practice_id: str, status: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice_id).values(status=status))
        await db.commit()


async def _preview(harness, practice, files: int):
    parts = [("files", (f"{n}.pdf", text_pdf(f"{NOTE_TEXT} {n}"), "application/pdf")) for n in range(files)]
    return await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)


async def test_a_trial_adds_files_up_to_its_daily_ceiling_and_a_paying_practice_has_none(harness, monkeypatch):
    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 3)
    practice = await practice_with_provider(harness)
    await _on(practice.id, "trial")
    assert (await upload_note(harness, practice, body=f"{NOTE_TEXT} One")).status_code == 200

    assert (await _preview(harness, practice, 1)).status_code == 200
    refused = await _preview(harness, practice, 3)
    assert (refused.status_code, refused.json()["message"]) == (409, TRIAL_FULL)
    second = await upload_note(harness, practice, file_name="two.pdf", body=f"{NOTE_TEXT} Two", day="2026-11-20")
    assert second.json()["accepted"] == ["two.pdf"]
    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 2)
    third = await upload_note(harness, practice, file_name="three.pdf", body=f"{NOTE_TEXT} Three")
    assert third.status_code == 409

    await _on(practice.id, "active")
    assert (await _preview(harness, practice, 2)).status_code == 200


async def test_files_added_more_than_a_day_ago_leave_room_again(harness, monkeypatch):
    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 2)
    practice = await practice_with_provider(harness)
    await _on(practice.id, "trial")
    async with SessionFactory() as db:
        for name in ("one", "two"):
            assert (await upload_note(harness, practice, file_name=f"{name}.pdf", body=name)).status_code == 200
        row = await db.get_one(Practice, practice.id)
        assert not await trial_limits.trial_has_room(db, row)
        for table in (Note, FileRead):
            await db.execute(update(table).values(created_at=utcnow() - timedelta(hours=25)))
        assert await db.scalar(select(func.count()).select_from(Note)) == 2
        assert await trial_limits.trial_has_room(db, row)


async def test_a_trial_at_its_ceiling_pulls_nothing_from_its_ehr_until_there_is_room(harness, ehr, monkeypatch):
    practice = await connected(harness)
    one_note(ehr)
    await _on(practice.id, "trial")
    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 0)
    assert await pull_again(harness, practice, NOW) == 0
    assert await runs(harness, practice) == []

    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 5)
    assert await pull_again(harness, practice, NOW) == 1
