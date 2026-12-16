from datetime import timedelta

import pytest

from app.core.calendar import today_in, zone_named
from app.core.db import SessionFactory
from app.core.errors import Invalid
from app.models import Practice as PracticeRow
from app.models import utcnow
from app.services.uploads import FHIR_SOURCE, INTAKE_SOURCE, UploadFile, UploadPlan, stage_intake_upload
from tests.builders import FILE_NAME, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf


async def _practice_today(practice_id: str):
    async with SessionFactory() as db:
        return today_in(zone_named((await db.get_one(PracticeRow, practice_id)).time_zone))


async def test_an_upload_dated_after_the_practice_today_is_refused_and_one_dated_today_is_taken(harness):
    practice = await practice_with_provider(harness)
    later = (utcnow().date() + timedelta(days=2)).isoformat()

    refused = await upload_note(harness, practice, day=later)
    taken = await upload_note(harness, practice, day=(await _practice_today(practice.id)).isoformat())

    assert (refused.status_code, refused.json()["message"]) == (
        422,
        f"{FILE_NAME}: the date of service {later} is in the future",
    )
    assert taken.status_code == 200, taken.text


@pytest.mark.parametrize("source", [INTAKE_SOURCE, FHIR_SOURCE])
async def test_every_channel_refuses_a_plan_dated_after_the_practice_today(harness, source):
    practice = await practice_with_provider(harness)
    later = utcnow().date() + timedelta(days=2)
    plan = UploadPlan(practice.provider_id, later, "11", "Established patient")

    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        files = [UploadFile("faxed.pdf", text_pdf(NOTE_TEXT), "99215", None)]
        with pytest.raises(Invalid, match=f"the date of service {later.isoformat()} is in the future"):
            await stage_intake_upload(db, harness.store, row, [(plan, files)], source=source)
