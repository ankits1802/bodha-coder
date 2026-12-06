from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity
from tests.api.membership_helpers import signed_in
from tests.builders import practice_with_member, practice_with_provider

SETTINGS = "/api/practice/repeat-visits"
DEFAULTS = {
    "windows": [{"visits": 4, "days": 7}, {"visits": 6, "days": 30}, {"visits": 10, "days": 90}],
    "skip_specialties": ["Cardiology"],
    "include_facility_rounds": False,
}
SHOWN = {**DEFAULTS, "copied_text_days": 90}


async def test_a_practice_without_a_saved_value_checks_the_default_windows_and_any_member_can_read_them(harness):
    await practice_with_member(harness, name="Sam Patel", email="sam@lakeside.example.com", role="coder")
    coder = await signed_in(harness, "sam@lakeside.example.com")

    shown = await harness.client.get(SETTINGS, headers=coder.headers)
    refused = await harness.client.put(SETTINGS, headers=coder.headers, json=DEFAULTS)

    assert (shown.status_code, shown.json()) == (200, SHOWN)
    assert (refused.status_code, refused.json()["message"]) == (403, "your role cannot do this")


async def test_an_admin_saves_windows_by_days_and_the_change_is_recorded(harness):
    practice = await practice_with_provider(harness)
    chosen = {
        "windows": [{"visits": 8, "days": 60}, {"visits": 2, "days": 1}],
        "skip_specialties": [" Surgery, General ", "Nephrology"],
        "include_facility_rounds": True,
    }

    saved = await harness.client.put(SETTINGS, headers=practice.admin, json=chosen)
    shown = await harness.client.get(SETTINGS, headers=practice.admin)

    expected = {
        "windows": [{"visits": 2, "days": 1}, {"visits": 8, "days": 60}],
        "skip_specialties": ["Surgery, General", "Nephrology"],
        "include_facility_rounds": True,
        "copied_text_days": 60,
    }
    assert (saved.status_code, saved.json(), shown.json()) == (200, expected, expected)
    async with SessionFactory() as db:
        details = (
            await db.scalars(
                select(Activity.detail).where(
                    Activity.practice_id == practice.id, Activity.action == "repeat visits saved"
                )
            )
        ).all()
    assert details == [
        "windows: 2 in 1 day, 8 in 60 days; specialties not checked: Surgery, General, Nephrology; "
        "facility rounds: included"
    ]


async def test_windows_that_cannot_be_checked_are_refused(harness):
    practice = await practice_with_provider(harness)
    week = {"visits": 4, "days": 7}
    rest = {"skip_specialties": [], "include_facility_rounds": False}

    for body, message in (
        ({"windows": [week, {"visits": 3, "days": 7}], **rest}, "each window needs its own number"),
        ({"windows": [week, week, week, week, week, week], **rest}, "windows"),
        ({"windows": [{"visits": 3, "days": 366}], **rest}, "days"),
        ({"windows": [{"visits": 1, "days": 7}], **rest}, "visits"),
        (
            {**rest, "windows": [week], "skip_specialties": ["Cardiology", "CARDIOLOGY"]},
            "each specialty is listed once",
        ),
        ({"windows": [week], "include_facility_rounds": False}, "skip_specialties"),
        ({"windows": [week], "skip_specialties": []}, "include_facility_rounds"),
    ):
        refused = await harness.client.put(SETTINGS, headers=practice.admin, json=body)
        assert refused.status_code == 422, body
        assert message in refused.json()["message"], refused.json()
    assert (await harness.client.get(SETTINGS, headers=practice.admin)).json() == SHOWN


async def test_the_copied_text_window_is_the_longest_window_kept_between_60_and_180_days(harness):
    practice = await practice_with_provider(harness)
    rest = {"skip_specialties": [], "include_facility_rounds": False}

    for windows, days in (
        ([{"visits": 2, "days": 1}, {"visits": 6, "days": 30}], 60),
        ([{"visits": 10, "days": 120}], 120),
        ([{"visits": 20, "days": 365}], 180),
        ([], 60),
    ):
        saved = await harness.client.put(SETTINGS, headers=practice.admin, json={"windows": windows, **rest})
        assert (saved.status_code, saved.json()["copied_text_days"]) == (200, days), windows
