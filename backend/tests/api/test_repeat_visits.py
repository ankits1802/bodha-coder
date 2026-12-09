from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select

from app.ai.contracts import EmReview, ReviewReport
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Note
from app.worker import process_one
from tests.batches import NoteFile, lines_pdf, note_ids_by_file, upload_batch
from tests.builders import DOCUMENTED, Practice, analysis_deps, practice_with_provider
from tests.fakes import ScriptedReviewer

SETTINGS = "/api/practice/repeat-visits"
DEFAULTS = {
    "windows": [{"visits": 4, "days": 7}, {"visits": 6, "days": 30}, {"visits": 10, "days": 90}],
    "skip_specialties": ["Cardiology"],
    "include_facility_rounds": False,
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
DAYS = {"A": date(2026, 11, 2), "B": date(2026, 11, 4), "C": date(2026, 11, 6), "D": date(2026, 11, 8)}
READ_SECONDS = 30
TIME_STATEMENT = "Total time spent on the date of the encounter was 25 minutes."
REPORT = ReviewReport(em=EmReview(code="99213", basis="Time", time_minutes=25, justification="Time documented."))
REPEATED = "R42"
DIZZY = "99213, R42"
HOSPITAL = "21"
AUDIT_OFF = {"em": True, "icd": True, "cdi": True, "audit": False, "mips": False, "hcc": False}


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


async def _visit(
    harness, practice: Practice, marker: str, *, billed: str = DIZZY, plan: list[str] = PLAN, place_code: str = "11"
) -> str:
    note = _note(marker, billed, plan)
    await upload_batch(harness, practice, practice.provider_id, DAYS[marker], [note], place_code=place_code)
    return note.name


async def _read(harness, icd_catalog, count: int) -> None:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(REPORT))
    for _ in range(count):
        assert await process_one(deps, get_settings()) is True


async def _risks(harness, practice: Practice, note_id: str, source: str) -> list[dict]:
    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return [item for item in response.json()["findings"] if item["key"].startswith(f"{source}:")]


async def _repeat_risks(harness, practice: Practice, note_id: str) -> list[dict]:
    return await _risks(harness, practice, note_id, "repeat_visit")


async def _visits(harness, icd_catalog, markers: str = "ABCD", **fourth: object) -> tuple[Practice, dict[str, str]]:
    practice = await practice_with_provider(harness)
    names = {marker: await _visit(harness, practice, marker, **(fourth if marker == "D" else {})) for marker in markers}
    await _read(harness, icd_catalog, len(markers))
    ids = await note_ids_by_file(harness, practice)
    return practice, {marker: ids[name] for marker, name in names.items()}


async def _save(harness, practice: Practice, body: dict) -> None:
    saved = await harness.client.put(SETTINGS, headers=practice.admin, json=body)
    assert saved.status_code == 200, saved.text


async def test_a_fourth_visit_in_a_week_for_one_problem_with_the_same_plan_is_a_medium_audit_risk(harness, icd_catalog):
    practice, ids = await _visits(harness, icd_catalog)

    assert await _repeat_risks(harness, practice, ids["C"]) == []
    [risk] = await _repeat_risks(harness, practice, ids["D"])
    assert (risk["kind"], risk["action"], risk["severity"], risk["key"]) == (
        "audit_risk",
        "info",
        "Medium",
        "repeat_visit:R42",
    )
    assert risk["title"] == "Seen 4 times in 7 days for R42 with the same plan"
    assert [" ".join(quote.split()) for quote in risk["evidence"]] == [" ".join(PLAN)]
    detail = risk["detail"]
    assert (detail["source"], detail["code"], detail["days"], detail["seen"], detail["previous"]) == (
        "repeat_visit",
        REPEATED,
        7,
        4,
        "2026-11-06",
    )
    assert detail["dates"] == ["2026-11-02", "2026-11-04", "2026-11-06", "2026-11-08"]
    assert detail["windows"] == [
        {"visits": 4, "days": 7, "seen": 4},
        {"visits": 6, "days": 30, "seen": 4},
        {"visits": 10, "days": 90, "seen": 4},
    ]
    note = await harness.client.get(f"/api/notes/{ids['D']}", headers=practice.admin)
    assert note.json()["note"]["lane"] != "compliance"


async def test_visits_read_out_of_order_raise_the_same_risk_on_the_fourth_visit(harness, icd_catalog):
    practice, ids = await _visits(harness, icd_catalog, "DCBA")

    [risk] = await _repeat_risks(harness, practice, ids["D"])
    assert (risk["title"], risk["detail"]["previous"]) == (
        "Seen 4 times in 7 days for R42 with the same plan",
        "2026-11-06",
    )
    assert risk["detail"]["dates"] == ["2026-11-02", "2026-11-04", "2026-11-06", "2026-11-08"]
    for marker in "ABC":
        assert await _repeat_risks(harness, practice, ids[marker]) == []


async def test_a_later_visit_another_transaction_holds_is_passed_over_and_caught_up_later(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    names = {marker: await _visit(harness, practice, marker) for marker in "DCBA"}
    await _read(harness, icd_catalog, 3)
    fourth = (await note_ids_by_file(harness, practice))[names["D"]]

    async with SessionFactory() as holder:
        await holder.scalar(select(Note).where(Note.id == fourth).with_for_update())
        await asyncio.wait_for(_read(harness, icd_catalog, 1), timeout=READ_SECONDS)
        await holder.rollback()

    assert await _repeat_risks(harness, practice, fourth) == []
    await _save(harness, practice, DEFAULTS)
    assert len(await _repeat_risks(harness, practice, fourth)) == 1


async def test_a_changed_plan_is_not_a_repeat_visit_risk(harness, icd_catalog):
    practice, ids = await _visits(harness, icd_catalog, plan=CHANGED_PLAN)

    assert await _repeat_risks(harness, practice, ids["D"]) == []


async def test_a_visit_billed_first_for_another_problem_does_not_count(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    names = [
        await _visit(harness, practice, "A"),
        await _visit(harness, practice, "B", billed="99213, I10, R42"),
        await _visit(harness, practice, "C"),
        await _visit(harness, practice, "D"),
    ]
    await _read(harness, icd_catalog, 4)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[names[3]]) == []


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
    await _visit(harness, practice, "C")
    fourth = await _visit(harness, practice, "D")
    await _read(harness, icd_catalog, 2)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[fourth]) == []


async def test_changing_the_billed_diagnosis_derives_the_risk_again_on_the_note_and_the_later_visits(
    harness, icd_catalog
):
    practice, ids = await _visits(harness, icd_catalog)

    for marker in "DB":
        edited = await harness.client.put(
            f"/api/notes/{ids[marker]}/billed-codes",
            headers=practice.admin,
            json={"codes": "99213, I10", "reason": DOCUMENTED},
        )
        assert edited.status_code == 200, edited.text
        assert await _repeat_risks(harness, practice, ids["D"]) == []
        restored = await harness.client.put(
            f"/api/notes/{ids[marker]}/billed-codes",
            headers=practice.admin,
            json={"codes": DIZZY, "reason": DOCUMENTED},
        )
        assert restored.status_code == 200, restored.text
        assert len(await _repeat_risks(harness, practice, ids["D"])) == 1


async def test_a_listed_specialty_is_not_checked_in_any_case(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _save(harness, practice, {**DEFAULTS, "skip_specialties": ["internal MEDICINE"]})
    names = [await _visit(harness, practice, marker) for marker in "ABCD"]
    await _read(harness, icd_catalog, 4)
    ids = await note_ids_by_file(harness, practice)

    assert await _repeat_risks(harness, practice, ids[names[3]]) == []


async def test_saving_the_settings_derives_the_risk_again_on_notes_still_waiting(harness, icd_catalog):
    practice, ids = await _visits(harness, icd_catalog)
    assert len(await _repeat_risks(harness, practice, ids["D"])) == 1

    await _save(harness, practice, {**DEFAULTS, "skip_specialties": ["Internal medicine"]})
    assert await _repeat_risks(harness, practice, ids["D"]) == []

    await _save(harness, practice, {**DEFAULTS, "windows": [{"visits": 6, "days": 30}]})
    assert await _repeat_risks(harness, practice, ids["D"]) == []

    await _save(harness, practice, DEFAULTS)
    assert len(await _repeat_risks(harness, practice, ids["D"])) == 1


async def test_hospital_rounds_skip_the_week_window_unless_the_practice_includes_them(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    names = {marker: await _visit(harness, practice, marker, place_code=HOSPITAL) for marker in "ABCD"}
    await _read(harness, icd_catalog, 4)
    ids = await note_ids_by_file(harness, practice)
    fourth = ids[names["D"]]
    assert await _repeat_risks(harness, practice, fourth) == []

    await _save(harness, practice, {**DEFAULTS, "include_facility_rounds": True})

    [risk] = await _repeat_risks(harness, practice, fourth)
    assert (risk["detail"]["days"], risk["detail"]["seen"]) == (7, 4)


async def test_copied_text_and_repeat_visit_risks_follow_the_practice_audit_switch(harness, icd_catalog):
    practice, ids = await _visits(harness, icd_catalog)
    assert len(await _repeat_risks(harness, practice, ids["D"])) == 1
    assert await _risks(harness, practice, ids["D"], "copied_text") != []

    off = await practice_with_provider(harness, name="Riverside", admin_email="admin@riverside.example.com")
    switched = await harness.client.put("/api/practice/checks", headers=off.admin, json={"checks": AUDIT_OFF})
    assert switched.status_code == 204, switched.text
    names = {marker: await _visit(harness, off, marker) for marker in "ABCD"}
    await _read(harness, icd_catalog, 4)
    fourth = (await note_ids_by_file(harness, off))[names["D"]]

    assert await _repeat_risks(harness, off, fourth) == []
    assert await _risks(harness, off, fourth, "copied_text") == []
    edited = await harness.client.put(
        f"/api/notes/{fourth}/billed-codes", headers=off.admin, json={"codes": DIZZY, "reason": DOCUMENTED}
    )
    assert edited.status_code == 200, edited.text
    await _save(harness, off, DEFAULTS)
    assert await _repeat_risks(harness, off, fourth) == []
    assert await _risks(harness, off, fourth, "copied_text") == []
