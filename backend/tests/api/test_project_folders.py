from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.quality_helpers import LOWER_BILLED, matching_report, raise_report
from tests.builders import invite_member, practice_with_provider, sign_in

HIGHER, CORRECT, LOWER = 1, 2, 3
OCTOBER_WEDNESDAY, NOVEMBER_MONDAY, NOVEMBER_SUNDAY = "2026-10-14", "2026-11-02", "2026-11-08"
BILLER_EMAIL = "biller@lakeside.example.com"


async def _three_outcomes_over_two_months(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    notes = {
        "higher": await read_audit_note(harness, practice, icd_catalog, project, HIGHER, day=OCTOBER_WEDNESDAY),
        "correct": await read_audit_note(
            harness, practice, icd_catalog, project, CORRECT, report=matching_report(), day=NOVEMBER_MONDAY
        ),
        "lower": await read_audit_note(
            harness,
            practice,
            icd_catalog,
            project,
            LOWER,
            report=raise_report(),
            billed=LOWER_BILLED,
            day=NOVEMBER_SUNDAY,
        ),
    }
    return practice, project, notes


def _folder(folder_id: str, start: str, end: str, figures: tuple[int, int, int, int]) -> dict:
    total, higher, lower, correct = figures
    return {
        "id": folder_id,
        "start": start,
        "end": end,
        "total": total,
        "billed_higher": higher,
        "billed_lower": lower,
        "level_correct": correct,
    }


async def test_project_folders_count_each_outcome_by_month_and_by_week_and_take_the_filters(harness, icd_catalog):
    practice, project, _ = await _three_outcomes_over_two_months(harness, icd_catalog)
    path = f"/api/audits/{project}/notes/folders"

    months = await harness.client.get(path, headers=practice.admin)
    weeks = await harness.client.get(path, headers=practice.admin, params={"by": "week"})
    higher_only = await harness.client.get(path, headers=practice.admin, params={"outcome": "billed_higher"})

    assert months.json() == {
        "folders": [
            _folder("2026-11", "2026-11-01", "2026-11-30", (2, 0, 1, 1)),
            _folder("2026-10", "2026-10-01", "2026-10-31", (1, 1, 0, 0)),
        ]
    }
    assert weeks.json() == {
        "folders": [
            _folder("2026-11-02", "2026-11-02", "2026-11-08", (2, 0, 1, 1)),
            _folder("2026-10-12", "2026-10-12", "2026-10-18", (1, 1, 0, 0)),
        ]
    }
    assert higher_only.json() == {"folders": [_folder("2026-10", "2026-10-01", "2026-10-31", (1, 1, 0, 0))]}


async def test_the_project_notes_table_pages_within_one_folder(harness, icd_catalog):
    practice, project, notes = await _three_outcomes_over_two_months(harness, icd_catalog)
    path = f"/api/audits/{project}/notes"

    november = (await harness.client.get(path, headers=practice.admin, params={"folder": "2026-11"})).json()
    week = (await harness.client.get(path, headers=practice.admin, params={"folder": "2026-11-02"})).json()
    lower_in_week = await harness.client.get(
        path, headers=practice.admin, params={"folder": "2026-11-02", "outcome": "billed_lower"}
    )
    tuesday = await harness.client.get(path, headers=practice.admin, params={"folder": "2026-11-03"})

    assert (november["total"], {item["id"] for item in november["items"]}) == (2, {notes["correct"], notes["lower"]})
    assert (week["total"], {item["id"] for item in week["items"]}) == (2, {notes["correct"], notes["lower"]})
    assert [item["id"] for item in lower_in_week.json()["items"]] == [notes["lower"]]
    assert (tuesday.status_code, tuesday.json()["message"]) == (
        422,
        "2026-11-03 is a Tuesday; a week starts on its Monday",
    )


async def test_project_folders_keep_the_projects_access_rules(harness):
    practice = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    project = await project_id(harness, practice)
    await invite_member(harness, practice, name="Casey Morgan", email=BILLER_EMAIL, role="biller")
    biller = await sign_in(harness.client, BILLER_EMAIL, secret_box=practice.secrets)
    path = f"/api/audits/{project}/notes/folders"

    empty = await harness.client.get(path, headers=practice.admin)
    from_biller = await harness.client.get(path, headers=biller)
    from_another_practice = await harness.client.get(path, headers=hillside.admin)

    assert (empty.status_code, empty.json()) == (200, {"folders": []})
    assert (from_biller.status_code, from_another_practice.status_code) == (403, 404)
