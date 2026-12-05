from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.ai.contracts import EmReview, ReviewReport
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Activity
from app.worker import process_one
from tests.api.membership_helpers import signed_in
from tests.batches import NoteFile, lines_pdf, note_ids_by_file, upload_batch
from tests.builders import DOCUMENTED, Practice, analysis_deps, practice_with_member, practice_with_provider
from tests.fakes import ScriptedReviewer

SETTINGS = "/api/practice/repeat-visits"
DEFAULTS = {
    "windows": [{"visits": 3, "days": 7}, {"visits": 6, "days": 30}, {"visits": 10, "days": 90}],
    "skip_specialties": [],
}
PLAN = [
    "Dizziness without vertigo, likely benign positional. Continue meclizine as needed, rise slowly",
    "from bed, keep fluids up and walk with the cane. No change to the current plan, return if",
    "symptoms worsen or new weakness appears.",
]
CHANGED_PLAN = [
    "Dizziness persists despite meclizine, so stop it and order an MRI of the brain with a referral",
    "to neurology this week. Check orthostatic vital signs at every shift and hold the evening",
    "blood pressure tablet until the review.",
]
DAYS = {"A": date(2026, 11, 2), "B": date(2026, 11, 4), "C": date(2026, 11, 6)}
TIME_STATEMENT = "Total time spent on the date of the encounter was 25 minutes."
REPORT = ReviewReport(em=EmReview(code="99213", basis="Time", time_minutes=25, justification="Time documented."))
REPEATED = "R42"
DIZZY = "99213, R42"


def _note(marker: str, billed: str, plan: list[str]) -> NoteFile:
    day = DAYS[marker]
    lines = [
        "Lakeside Nursing Center progress note",
        "Patient: Ana Diaz",
        "History of present illness:",
        f"Seen again for dizziness, visit marker {marker}, no falls since the last visit.",
        "Assessment and plan:",
        *plan,
        "Orders:",
        TIME_STATEMENT,
        "Electronically signed by the attending provider",
    ]
    return NoteFile(f"{day.isoformat()} - Ana Diaz - 99213 - Progress.pdf", lines_pdf(lines), billed)


async def _visit(harness, practice: Practice, marker: str, *, billed: str = DIZZY, plan: list[str] = PLAN) -> str:
    note = _note(marker, billed, plan)
    await upload_batch(harness, practice, practice.provider_id, DAYS[marker], [note])
    return note.name


async def _read(harness, icd_catalog, count: int) -> None:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(REPORT))
    for _ in range(count):
        assert await process_one(deps, get_settings()) is True


async def _repeat_risks(harness, practice: Practice, note_id: str) -> list[dict]:
    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return [finding for finding in response.json()["findings"] if finding["key"].startswith("repeat_visit:")]


async def _third_visit(harness, icd_catalog, **third: object) -> tuple[Practice, dict[str, str]]:
    practice = await practice_with_provider(harness)
    names = {"A": await _visit(harness, practice, "A"), "B": await _visit(harness, practice, "B")}
    names["C"] = await _visit(harness, practice, "C", **third)
    await _read(harness, icd_catalog, 3)
    ids = await note_ids_by_file(harness, practice)
    return practice, {marker: ids[name] for marker, name in names.items()}


async def test_a_third_visit_in_a_week_for_one_problem_with_the_same_plan_is_a_medium_audit_risk(harness, icd_catalog):
    practice, ids = await _third_visit(harness, icd_catalog)

    assert await _repeat_risks(harness, practice, ids["B"]) == []
    [risk] = await _repeat_risks(harness, practice, ids["C"])
    assert (risk["kind"], risk["action"], risk["severity"], risk["key"]) == (
        "audit_risk",
        "info",
        "Medium",
        "repeat_visit:R42",
    )
    assert risk["title"] == "Seen 3 times in 7 days for R42 with the same plan"
    assert [" ".join(quote.split()) for quote in risk["evidence"]] == [" ".join(PLAN)]
    detail = risk["detail"]
    assert (detail["source"], detail["code"], detail["days"], detail["seen"], detail["previous"]) == (
        "repeat_visit",
        REPEATED,
        7,
        3,
        "2026-11-04",
    )
    assert detail["dates"] == ["2026-11-02", "2026-11-04", "2026-11-06"]
    assert detail["windows"] == [
        {"visits": 3, "days": 7, "seen": 3},
        {"visits": 6, "days": 30, "seen": 3},
        {"visits": 10, "days": 90, "seen": 3},
    ]
    note = await harness.client.get(f"/api/notes/{ids['C']}", headers=practice.admin)
    assert note.json()["note"]["lane"] != "compliance"


async def test_a_changed_plan_is_not_a_repeat_visit_risk(harness, icd_catalog):
    practice, ids = await _third_visit(harness, icd_catalog, plan=CHANGED_PLAN)

    assert await _repeat_risks(harness, practice, ids["C"]) == []


async def test_a_visit_billed_first_for_another_problem_does_not_count(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    names = [
        await _visit(harness, practice, "A"),
        await _visit(harness, practice, "B", billed="99213, I10, R42"),
        await _visit(harness, practice, "C"),
    ]
    await _read(harness, icd_catalog, 3)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[names[2]]) == []


async def test_a_voided_visit_does_not_count(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _visit(harness, practice, "A")
    second = await _visit(harness, practice, "B")
    await _read(harness, icd_catalog, 2)
    voided = (await note_ids_by_file(harness, practice))[second]
    void = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [voided], "reason": "Uploaded twice"}
    )
    assert void.status_code == 200, void.text
    third = await _visit(harness, practice, "C")
    await _read(harness, icd_catalog, 1)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[third]) == []


async def test_changing_the_billed_diagnosis_derives_the_risk_again(harness, icd_catalog):
    practice, ids = await _third_visit(harness, icd_catalog)

    edited = await harness.client.put(
        f"/api/notes/{ids['C']}/billed-codes",
        headers=practice.admin,
        json={"codes": "99213, I10", "reason": DOCUMENTED},
    )

    assert edited.status_code == 200, edited.text
    assert await _repeat_risks(harness, practice, ids["C"]) == []


async def test_a_listed_specialty_is_not_checked_in_any_case(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    saved = await harness.client.put(
        SETTINGS, headers=practice.admin, json={**DEFAULTS, "skip_specialties": ["internal MEDICINE"]}
    )
    assert saved.status_code == 200, saved.text
    names = [await _visit(harness, practice, marker) for marker in "ABC"]
    await _read(harness, icd_catalog, 3)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[names[2]]) == []


async def test_a_practice_without_a_saved_value_checks_the_default_windows_and_any_member_can_read_them(harness):
    await practice_with_member(harness, name="Sam Patel", email="sam@lakeside.example.com", role="coder")
    coder = await signed_in(harness, "sam@lakeside.example.com")

    shown = await harness.client.get(SETTINGS, headers=coder.headers)
    refused = await harness.client.put(SETTINGS, headers=coder.headers, json=DEFAULTS)

    assert (shown.status_code, shown.json()) == (200, DEFAULTS)
    assert (refused.status_code, refused.json()["message"]) == (403, "your role cannot do this")


async def test_an_admin_saves_windows_by_days_and_the_change_is_recorded(harness):
    practice = await practice_with_provider(harness)
    chosen = {
        "windows": [{"visits": 8, "days": 60}, {"visits": 2, "days": 1}],
        "skip_specialties": [" Cardiology ", "Nephrology"],
    }

    saved = await harness.client.put(SETTINGS, headers=practice.admin, json=chosen)
    shown = await harness.client.get(SETTINGS, headers=practice.admin)

    expected = {
        "windows": [{"visits": 2, "days": 1}, {"visits": 8, "days": 60}],
        "skip_specialties": ["Cardiology", "Nephrology"],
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
    assert details == ["windows: 2 in 1 day, 8 in 60 days; specialties not checked: Cardiology, Nephrology"]


async def test_windows_that_cannot_be_checked_are_refused(harness):
    practice = await practice_with_provider(harness)
    week = {"visits": 3, "days": 7}

    for body, message in (
        ({"windows": [week, {"visits": 4, "days": 7}], "skip_specialties": []}, "each window needs its own number"),
        ({"windows": [week, week, week, week, week, week], "skip_specialties": []}, "windows"),
        ({"windows": [{"visits": 3, "days": 366}], "skip_specialties": []}, "days"),
        ({"windows": [{"visits": 1, "days": 7}], "skip_specialties": []}, "visits"),
        ({"windows": [week], "skip_specialties": ["Cardiology", "CARDIOLOGY"]}, "each specialty is listed once"),
        ({"windows": [week]}, "skip_specialties"),
    ):
        refused = await harness.client.put(SETTINGS, headers=practice.admin, json=body)
        assert refused.status_code == 422, body
        assert message in refused.json()["message"], refused.json()
    assert (await harness.client.get(SETTINGS, headers=practice.admin)).json() == DEFAULTS
