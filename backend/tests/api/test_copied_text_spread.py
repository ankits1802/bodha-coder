from __future__ import annotations

from datetime import date, timedelta

from app.ai.contracts import EmReview, ReviewReport
from app.core.config import get_settings
from app.worker import process_one
from tests.batches import NoteFile, add_provider, lines_pdf, note_ids_by_file, upload_batch
from tests.builders import Practice, analysis_deps, practice_with_provider
from tests.fakes import ScriptedReviewer

PLAN = [
    "Advanced dementia with dependence in all activities of daily living. Staff to continue",
    "redirection, offer finger foods at every meal and weigh weekly. Continue the current",
    "care plan and reassess at the next visit.",
]
HISTORIES = {
    "A": "She walked to the dining room twice this week and had one fall without injury on the night shift.",
    "B": "He reports knee pain after physical therapy, uses the walker indoors and sleeps well with no cough.",
    "C": "Family visited on Sunday, appetite is fair, weight is down two pounds and the wound is healing well.",
    "D": "She slept through the night, took all her medicines and joined the music group on Tuesday afternoon.",
}
PATIENTS = {"A": "Ana Diaz", "B": "Ben Cole", "C": "Cara Lim", "D": "Dan Ruiz"}
REPORT = ReviewReport(em=EmReview(code="99214", basis="Time", time_minutes=35, justification="Time documented."))
LAST_DAY = date(2026, 11, 23)
SIXTY_DAY_WINDOWS = [{"visits": 4, "days": 7}, {"visits": 6, "days": 30}]


def _note(marker: str, day: date) -> NoteFile:
    lines = [
        "Lakeside Nursing Center progress note",
        f"Patient: {PATIENTS[marker]}",
        "History of present illness:",
        f"Seen for routine follow-up, visit marker {marker}.",
        HISTORIES[marker],
        "Assessment and plan:",
        *PLAN,
        "Electronically signed by the attending provider",
    ]
    return NoteFile(f"{day.isoformat()} - {PATIENTS[marker]} - 99214 - Progress.pdf", lines_pdf(lines), "99214")


async def _sixty_day_practice(harness) -> Practice:
    practice = await practice_with_provider(harness)
    body = {"windows": SIXTY_DAY_WINDOWS, "skip_specialties": [], "include_facility_rounds": False}
    saved = await harness.client.put("/api/practice/repeat-visits", headers=practice.admin, json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["copied_text_days"] == 60
    return practice


async def _plan_of_last_visit(harness, icd_catalog, practice: Practice, visits: dict[str, tuple[date, str]]) -> dict:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(REPORT))
    for marker, (day, provider_id) in visits.items():
        await upload_batch(harness, practice, provider_id, day, [_note(marker, day)])
        assert await process_one(deps, get_settings()) is True
    last = (await note_ids_by_file(harness, practice))[_note("D", LAST_DAY).name]
    detail = await harness.client.get(f"/api/notes/{last}", headers=practice.admin)
    assert detail.status_code == 200, detail.text
    found = [item for item in detail.json()["findings"] if item["key"].startswith("copied_text:same_passage:")]
    return found[0]["detail"] if found else {}


async def test_the_window_counts_a_visit_on_its_first_day(harness, icd_catalog):
    practice = await _sixty_day_practice(harness)
    own = practice.provider_id
    visits = {"A": (LAST_DAY - timedelta(days=60), own), "B": (date(2026, 10, 20), own), "D": (LAST_DAY, own)}

    plan = await _plan_of_last_visit(harness, icd_catalog, practice, visits)

    assert (plan["notes"], plan["patients"], plan["since"]) == (3, 3, "2026-09-24")


async def test_the_window_leaves_out_a_visit_the_day_before_it_starts(harness, icd_catalog):
    practice = await _sixty_day_practice(harness)
    own = practice.provider_id
    visits = {"A": (LAST_DAY - timedelta(days=61), own), "B": (date(2026, 10, 20), own), "D": (LAST_DAY, own)}

    assert await _plan_of_last_visit(harness, icd_catalog, practice, visits) == {}


async def test_another_providers_copy_of_the_passage_is_not_counted(harness, icd_catalog):
    practice = await _sixty_day_practice(harness)
    own = practice.provider_id
    other = await add_provider(harness, practice, name="Omar Nash", specialty=None)
    visits = {
        "A": (date(2026, 10, 1), own),
        "B": (date(2026, 10, 20), own),
        "C": (date(2026, 11, 2), other),
        "D": (LAST_DAY, own),
    }

    plan = await _plan_of_last_visit(harness, icd_catalog, practice, visits)

    assert (plan["notes"], plan["patients"], plan["since"]) == (3, 3, "2026-10-01")
