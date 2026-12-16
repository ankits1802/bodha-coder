from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.api.queue_helpers import queue_rows, upload_days
from tests.builders import BILLED, practice_with_provider, read_next_note

FOLDERS = "/api/notes/folders"
SUNDAY, MONDAY = "2026-11-22", "2026-11-23"
NEW_YEARS_EVE, NEW_YEARS_DAY = "2025-12-31", "2026-01-01"
LAST_OF_NOVEMBER, SUNDAY_IN_DECEMBER = "2026-11-30", "2026-12-06"
NOT_A_FOLDER = "is not a folder; give a month (YYYY-MM) or the Monday that starts a week (YYYY-MM-DD)"


async def _folders(harness, headers, **params) -> list[dict]:
    found = await harness.client.get(FOLDERS, headers=headers, params=params)
    assert found.status_code == 200, found.text
    return found.json()["folders"]


def _spans(folders: list[dict]) -> list[tuple[str, str, str, int]]:
    return [(folder["id"], folder["start"], folder["end"], folder["total"]) for folder in folders]


async def test_notes_fall_into_the_month_of_their_date_of_service_newest_first(harness):
    practice = await practice_with_provider(harness)
    await upload_days(harness, practice, practice.admin, [SUNDAY, MONDAY, NEW_YEARS_EVE, NEW_YEARS_DAY])

    months = await _folders(harness, practice.admin)
    asked_for_months = await _folders(harness, practice.admin, by="month")

    assert _spans(months) == [
        ("2026-11", "2026-11-01", "2026-11-30", 2),
        ("2026-01", "2026-01-01", "2026-01-31", 1),
        ("2025-12", "2025-12-01", "2025-12-31", 1),
    ]
    assert [(folder["ready"], folder["reading"], folder["failed"], folder["next_note_id"]) for folder in months] == [
        (0, 2, 0, None),
        (0, 1, 0, None),
        (0, 1, 0, None),
    ]
    assert asked_for_months == months


async def test_a_week_runs_from_monday_to_sunday_across_a_month_and_a_year(harness):
    practice = await practice_with_provider(harness)
    days = [SUNDAY, MONDAY, NEW_YEARS_EVE, NEW_YEARS_DAY, LAST_OF_NOVEMBER, SUNDAY_IN_DECEMBER]
    await upload_days(harness, practice, practice.admin, days)

    weeks = await _folders(harness, practice.admin, by="week")

    assert _spans(weeks) == [
        ("2026-11-30", "2026-11-30", "2026-12-06", 2),
        ("2026-11-23", "2026-11-23", "2026-11-29", 1),
        ("2026-11-16", "2026-11-16", "2026-11-22", 1),
        ("2025-12-29", "2025-12-29", "2026-01-04", 2),
    ]


async def test_a_folder_names_its_first_ready_note_and_limits_the_list_and_its_count_to_its_days(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await upload_days(harness, practice, practice.admin, [NEW_YEARS_EVE, NEW_YEARS_DAY, SUNDAY])
    for _ in range(3):
        await read_next_note(harness, icd_catalog)
    everything = await queue_rows(harness, practice.admin)
    by_day = {row["service_date"]: row["id"] for row in everything["items"]}

    weeks = await _folders(harness, practice.admin, by="week")
    year_end = await queue_rows(harness, practice.admin, folder="2025-12-29")
    january = await queue_rows(harness, practice.admin, folder="2026-01")

    assert [(folder["id"], folder["total"], folder["ready"], folder["next_note_id"]) for folder in weeks] == [
        ("2026-11-16", 1, 1, by_day[SUNDAY]),
        ("2025-12-29", 2, 2, by_day[NEW_YEARS_EVE]),
    ]
    assert everything["total"] == 3
    assert (year_end["total"], sorted(row["service_date"] for row in year_end["items"])) == (
        2,
        [NEW_YEARS_EVE, NEW_YEARS_DAY],
    )
    assert (january["total"], [row["service_date"] for row in january["items"]]) == (1, [NEW_YEARS_DAY])


async def test_the_folders_take_the_queue_filters_and_a_batch_as_one_of_them(harness):
    practice = await practice_with_provider(harness)
    first = await upload_days(harness, practice, practice.admin, [SUNDAY, NEW_YEARS_EVE])
    await upload_days(harness, practice, practice.admin, [MONDAY])

    one_batch = await _folders(harness, practice.admin, batch=first["run_id"])
    coder_lane = await _folders(harness, practice.admin, lane="coder")
    batch_and_month = await queue_rows(harness, practice.admin, batch=first["run_id"], folder="2026-11")

    assert _spans(one_batch) == [
        ("2026-11", "2026-11-01", "2026-11-30", 1),
        ("2025-12", "2025-12-01", "2025-12-31", 1),
    ]
    assert coder_lane == []
    assert (batch_and_month["total"], [row["service_date"] for row in batch_and_month["items"]]) == (1, [SUNDAY])


async def test_a_folder_that_is_not_a_month_or_the_monday_of_a_week_is_refused_and_says_why(harness):
    practice = await practice_with_provider(harness)
    expected = {
        "2026-11-17": "2026-11-17 is a Tuesday; a week starts on its Monday",
        "2026-11-22": "2026-11-22 is a Sunday; a week starts on its Monday",
        "2026-13": "2026-13 is not a month (YYYY-MM)",
        "2026-11-31": "2026-11-31 is not a day (YYYY-MM-DD)",
        "Nov 2026": f"Nov 2026 {NOT_A_FOLDER}",
        "2026-1": f"2026-1 {NOT_A_FOLDER}",
    }

    answers = {}
    for folder in expected:
        refused = await harness.client.get("/api/notes", headers=practice.admin, params={"folder": folder})
        answers[folder] = (refused.status_code, refused.json()["message"])
    wrong_kind = await harness.client.get(FOLDERS, headers=practice.admin, params={"by": "year"})

    assert answers == {folder: (422, message) for folder, message in expected.items()}
    assert wrong_kind.status_code == 422


async def test_a_project_queue_has_its_own_folders_and_another_practice_sees_none(harness):
    practice = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    await upload_days(harness, practice, practice.admin, [SUNDAY])
    project = await project_id(harness, practice)
    audited = await upload_into(harness, practice, project, {file_for(1): BILLED})
    assert audited.status_code == 200, audited.text

    plain = await _folders(harness, practice.admin)
    scoped = await _folders(harness, practice.admin, project_id=project)
    stranger = await harness.client.get(FOLDERS, headers=hillside.admin, params={"project_id": project})

    assert _spans(plain) == [("2026-11", "2026-11-01", "2026-11-30", 1)]
    assert _spans(scoped) == [("2026-10", "2026-10-01", "2026-10-31", 1)]
    assert await _folders(harness, hillside.admin) == []
    assert stranger.status_code == 404
