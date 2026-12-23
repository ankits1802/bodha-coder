from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from sqlalchemy import update

from app.adapters.fake_ocr import FakePageReader
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Practice, utcnow
from app.services import trial_limits
from app.services.trial_limits import TRIAL_FULL
from app.worker import RateLimitPause, split_once
from tests.api.ehr_helpers import NOW, connected, one_note, pull_again, runs
from tests.builders import practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf
from tests.scans import SCAN_LINES, pictured_pdf
from tests.sources import ANA, BEN, hold, pages_pdf, splitting_deps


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
        tomorrow = utcnow() + timedelta(hours=25)
        monkeypatch.setattr(trial_limits, "utcnow", lambda: tomorrow)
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


async def test_files_held_to_split_count_towards_the_daily_ceiling_of_a_trial(harness, monkeypatch):
    monkeypatch.setattr(trial_limits, "TRIAL_FILES_A_DAY", 1)
    practice = await practice_with_provider(harness)
    await _on(practice.id, "trial")
    first, second = pages_pdf([ANA, BEN]), pages_pdf([BEN, ANA])

    held = await hold(harness, practice.admin, data=first)
    refused = await hold(harness, practice.admin, data=second)
    again = await hold(harness, practice.admin, data=first)
    preview = await _preview(harness, practice, 1)
    await _on(practice.id, "active")
    paying = await hold(harness, practice.admin, data=second)

    assert held.status_code == 200, held.text
    assert (refused.status_code, refused.json()["message"]) == (409, TRIAL_FULL)
    assert (again.status_code, again.json()["id"]) == (200, held.json()["id"])
    assert (preview.status_code, paying.status_code) == (409, 200)


async def test_a_trial_reads_scanned_pages_up_to_the_cap_and_a_paying_practice_all_of_them(
    harness, icd_catalog, monkeypatch
):
    monkeypatch.setattr(trial_limits, "SCAN_PAGE_CAP", 2)
    practice = await practice_with_provider(harness)
    read = []
    for status, pages in (("trial", 4), ("active", 5)):
        await _on(practice.id, status)
        assert (await hold(harness, practice.admin, data=pictured_pdf([None] * pages))).status_code == 200
        reader = FakePageReader(SCAN_LINES)
        deps = replace(splitting_deps(harness, icd_catalog), pages=reader)
        assert await split_once(deps, get_settings(), RateLimitPause()) is True
        read.append(len(reader.pages))

    assert read == [2, 5]
