import json

from app.ai.prompts.context import encounter_context
from app.core.config import get_settings
from app.worker import process_one
from tests.api.review_helpers import note_detail
from tests.builders import (
    DOCUMENTED,
    analysis_deps,
    marisol_report,
    practice_with_provider,
    read_next_note,
    reviewed_note,
)
from tests.fakes import NOTE_TEXT, ScriptedReviewer, text_pdf

SERVICE_DAY = "2026-11-24"
BATCH = "Established patient"


def _changes(detail: dict) -> list[tuple]:
    return [(row["field"], row["old"], row["new"], row["reason"], row["by"]) for row in detail["history"]["changes"]]


async def _upload(harness, practice, files: dict[str, dict]):
    details = [
        {"provider_id": practice.provider_id, "service_date": SERVICE_DAY, "place_code": "11", **row}
        for row in files.values()
    ]
    parts = [("files", (name, text_pdf(f"{NOTE_TEXT} {name}"), "application/pdf")) for name in files]
    return await harness.client.post(
        "/api/uploads", headers=practice.admin, data={"visit_type": BATCH, "details": json.dumps(details)}, files=parts
    )


async def test_an_uploaded_note_takes_its_visit_type_from_the_billed_code_unless_a_person_chose_one(harness):
    practice = await practice_with_provider(harness)
    uploaded = await _upload(
        harness,
        practice,
        {
            "initial.pdf": {"billed": "99304, I10", "visit_type": None},
            "chosen.pdf": {"billed": "99304", "visit_type": "Established patient"},
            "office.pdf": {"billed": "99214", "visit_type": None},
        },
    )
    assert uploaded.status_code == 200, uploaded.text
    notes = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"]
    ids = {row["file_name"]: row["id"] for row in notes}

    initial = await note_detail(harness, practice, ids["initial.pdf"])
    chosen = await note_detail(harness, practice, ids["chosen.pdf"])
    office = await note_detail(harness, practice, ids["office.pdf"])

    assert initial["note"]["visit_type"] == "Initial visit"
    assert _changes(initial) == [("visit_type", BATCH, "Initial visit", "from billed code 99304", None)]
    assert chosen["note"]["visit_type"] == "Established patient"
    assert _changes(chosen) == [("visit_type", BATCH, "Established patient", "chosen at upload", "Practice Admin")]
    assert (office["note"]["visit_type"], _changes(office)) == ("Established patient", [])


async def test_a_billed_code_edit_moves_the_visit_type_and_reads_the_note_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes",
        headers=practice.admin,
        json={"codes": "99309, I10, E11.9, N18.30", "reason": DOCUMENTED},
    )

    assert edited.status_code == 200, edited.text
    detail = edited.json()
    assert (detail["note"]["visit_type"], detail["note"]["status"]) == ("Subsequent visit", "queued")
    assert detail["history"]["analyses"][-1]["reason"] == "visit_type"
    assert _changes(detail)[-1] == ("visit_type", BATCH, "Subsequent visit", "from billed code 99309", None)


async def test_a_visit_type_a_person_chose_wins_over_a_later_billed_code_edit(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    chosen = await harness.client.put(
        f"/api/notes/{note_id}/visit-type", headers=practice.admin, json={"visit_type": "New patient"}
    )
    assert chosen.status_code == 200, chosen.text
    await read_next_note(harness, icd_catalog)

    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes",
        headers=practice.admin,
        json={"codes": "99309, I10, E11.9, N18.30", "reason": DOCUMENTED},
    )

    assert edited.status_code == 200, edited.text
    assert (edited.json()["note"]["visit_type"], edited.json()["note"]["status"]) == ("New patient", "ready")


async def test_the_reading_is_told_where_the_visit_type_came_from(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    uploaded = await _upload(
        harness,
        practice,
        {
            "billed.pdf": {"billed": "99306, I10", "visit_type": None},
            "chosen.pdf": {"billed": "99306", "visit_type": "Subsequent visit"},
            "setting.pdf": {"billed": "99214", "visit_type": None},
        },
    )
    assert uploaded.status_code == 200, uploaded.text
    reviewer = ScriptedReviewer(marisol_report())
    deps = analysis_deps(harness, icd_catalog, reviewer)
    for _ in range(3):
        assert await process_one(deps, get_settings()) is True

    sources = {(inputs.visit_type, inputs.visit_type_source) for inputs in reviewer.calls}
    assert sources == {
        ("Initial visit", "billed_code"),
        ("Subsequent visit", "person"),
        ("Established patient", "setting"),
    }
    facts = {encounter_context(inputs)["visitTypeSource"] for inputs in reviewer.calls}
    assert facts == {"billed_code", "person", "setting"}
