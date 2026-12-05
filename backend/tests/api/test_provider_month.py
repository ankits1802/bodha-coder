from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from tests.api.review_helpers import answered_lower_level
from tests.batches import NoteFile, add_provider, note_ids_by_file, upload_batch
from tests.builders import practice_with_provider
from tests.fakes import NOTE_TEXT, text_pdf

ZERO = {
    "matched": 0,
    "billed_too_high": 0,
    "billed_too_low": 0,
    "asked": 0,
    "flagged": 0,
    "high_risk": 0,
    "straight_to_billing": 0,
    "copied_text": 0,
    "accepted_lower": 0,
    "added_addendum": 0,
    "approved_higher": 0,
    "kept_billed": 0,
}


def _files(prefix: str, count: int) -> list[NoteFile]:
    return [
        NoteFile(f"{prefix} {index}.pdf", text_pdf(f"{NOTE_TEXT} {prefix} {index}"), "99213") for index in range(count)
    ]


async def test_visits_are_counted_per_provider_by_the_month_of_their_service_date(harness):
    practice = await practice_with_provider(harness)
    haddad = await add_provider(harness, practice, name="Omar Haddad", specialty="Family medicine")
    await upload_batch(harness, practice, practice.provider_id, date(2026, 10, 1), _files("first", 2))
    await upload_batch(harness, practice, practice.provider_id, date(2026, 10, 31), _files("last", 2))
    await upload_batch(harness, practice, haddad, date(2026, 10, 15), _files("haddad", 1))
    await upload_batch(harness, practice, practice.provider_id, date(2026, 9, 30), _files("before", 1))
    await upload_batch(harness, practice, haddad, date(2026, 11, 1), _files("after", 1))
    voided = (await note_ids_by_file(harness, practice))["last 1.pdf"]
    void = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [voided], "reason": "Uploaded twice"}
    )
    assert void.status_code == 200, void.text

    response = await harness.client.get("/api/insights/providers?month=2026-10", headers=practice.admin)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["month"] == "2026-10"
    assert body["providers"] == [
        {"provider_id": practice.provider_id, "provider_name": "Elena Varga", "notes": 3, **ZERO},
        {"provider_id": haddad, "provider_name": "Omar Haddad", "notes": 1, **ZERO},
    ]


async def test_without_a_month_the_practice_s_current_month_is_shown(harness):
    practice = await practice_with_provider(harness)
    today = datetime.now(ZoneInfo("America/Chicago")).date()

    response = await harness.client.get("/api/insights/providers", headers=practice.admin)

    assert response.status_code == 200, response.text
    assert response.json() == {"month": f"{today.year:04d}-{today.month:02d}", "providers": []}


@pytest.mark.parametrize(("answer", "counted"), [("accept", "accepted_lower"), ("addendum", "added_addendum")])
async def test_each_answer_on_a_visit_level_is_counted_in_the_month_of_the_visit(harness, icd_catalog, answer, counted):
    practice, _ = await answered_lower_level(harness, icd_catalog, answer)

    november = await harness.client.get("/api/insights/providers?month=2026-11", headers=practice.admin)
    october = await harness.client.get("/api/insights/providers?month=2026-10", headers=practice.admin)

    [row] = november.json()["providers"]
    answers = ("accepted_lower", "added_addendum", "approved_higher", "kept_billed")
    assert {key: row[key] for key in answers} == {**dict.fromkeys(answers, 0), counted: 1}
    assert october.json()["providers"] == []


@pytest.mark.parametrize("month", ["2026-13", "October"])
async def test_a_month_that_is_not_a_month_is_refused(harness, month):
    practice = await practice_with_provider(harness)
    response = await harness.client.get(f"/api/insights/providers?month={month}", headers=practice.admin)
    assert response.status_code == 422, response.text
