from __future__ import annotations

from sqlalchemy import select

from app.ai.contracts import ModifierSuggestion, ReviewReport
from app.codes.billing_codes import Code
from app.core.db import SessionFactory
from app.models import Note, User
from app.services.audit_verdicts import Verdict, record_verdict
from app.services.claim_snapshots import Approver
from tests.api.audit_helpers import file_for, new_project, read_audit_note, upload_into
from tests.api.quality_helpers import LOWER_BILLED, matching_report, raise_report
from tests.api.test_audit_other_family import ADMIN_EMAIL, confirmed_at
from tests.builders import Harness, Practice, practice_with_provider
from tests.em_reports import em_at

HIGHER, CORRECT, LOWER, MODIFIER, AUDITED, OTHER_FAMILY, UNREAD, VOIDED = range(1, 9)
OCTOBER, JUNE_2025 = ("2026-10", "2026-10-01", "2026-10-31"), ("2025-06", "2025-06-01", "2025-06-30")
CODER_FILE = "File name,Patient,Date of service,Code\n"
COUNTED = (
    "total",
    "read",
    "unread",
    "failed",
    "audited",
    "level_correct",
    "billed_higher",
    "billed_lower",
    "compared",
    "agreed",
)


def with_modifier_25() -> ReviewReport:
    em = em_at(
        "99215",
        "High",
        justification="High decision-making.",
        evidence=["A1c 8.4"],
        modifiers=[ModifierSuggestion(modifier="25", code="99215")],
    )
    return matching_report().model_copy(update={"em": em})


async def confirm(note_id: str, code: str) -> None:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        admin = (await db.scalars(select(User).where(User.email == ADMIN_EMAIL))).one()
        by = Approver(admin.id, admin.name, "admin")
        await record_verdict(
            db, note, (Code(code, "CPT"), Code("I10", "ICD-10")), [], by=by, verdict=Verdict("approved")
        )
        await db.commit()


async def import_coder_levels(harness: Harness, practice: Practice, project: str, rows: str) -> None:
    imported = await harness.client.post(
        f"/api/audits/{project}/coder-levels",
        headers=practice.admin,
        files=[("file", ("coder.csv", (CODER_FILE + rows).encode(), "text/csv"))],
    )
    assert imported.status_code == 200, imported.text


async def upload_unread(harness: Harness, practice: Practice, project: str, index: int) -> str:
    name = file_for(index)
    uploaded = await upload_into(harness, practice, project, {name: "99215, I10"})
    assert uploaded.status_code == 200, uploaded.text
    listing = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    return next(item["id"] for item in listing.json()["items"] if item["file_name"] == name)


async def read_notes(harness: Harness, practice: Practice, icd_catalog, project: str) -> dict[int, str]:
    notes = {
        HIGHER: await read_audit_note(harness, practice, icd_catalog, project, HIGHER),
        CORRECT: await read_audit_note(harness, practice, icd_catalog, project, CORRECT, report=matching_report()),
        LOWER: await read_audit_note(
            harness, practice, icd_catalog, project, LOWER, report=raise_report(), billed=LOWER_BILLED
        ),
        MODIFIER: await read_audit_note(harness, practice, icd_catalog, project, MODIFIER, report=with_modifier_25()),
        AUDITED: await read_audit_note(harness, practice, icd_catalog, project, AUDITED),
    }
    await confirm(notes[AUDITED], "99215")
    notes[OTHER_FAMILY] = await confirmed_at(harness, practice, icd_catalog, project, (OTHER_FAMILY, "99309", "99306"))
    return notes


async def mixed_project(harness: Harness, icd_catalog) -> tuple[Practice, str, dict[int, str]]:
    practice = await practice_with_provider(harness)
    created = await new_project(harness, practice, starts_on="2025-01-01", ends_on="2026-12-31")
    assert created.status_code == 200, created.text
    project = created.json()["id"]
    notes = await read_notes(harness, practice, icd_catalog, project)
    rows = f"{file_for(HIGHER)},,,99214\n{file_for(CORRECT)},,,99214\n{file_for(LOWER, LOWER_BILLED)},,,99213\n"
    await import_coder_levels(harness, practice, project, rows)
    await import_coder_levels(harness, practice, project, f"{file_for(CORRECT)},,,99215\n")
    notes[UNREAD] = await upload_unread(harness, practice, project, UNREAD)
    notes[VOIDED] = await upload_unread(harness, practice, project, VOIDED)
    voided = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [notes[VOIDED]], "reason": "uploaded twice"}
    )
    assert voided.status_code == 200, voided.text
    return practice, project, notes


def folder(days: tuple[str, str, str], total: int, higher: int, lower: int, correct: int) -> dict:
    folder_id, start, end = days
    figures = {"total": total, "billed_higher": higher, "billed_lower": lower, "level_correct": correct}
    return {"id": folder_id, "start": start, "end": end, **figures}


def levels(page: dict) -> dict[str, tuple]:
    return {
        item["id"]: (item["outcome"], item["billed"], item["bodha"], item["audited_level"], item["coder"])
        for item in page["items"]
    }


async def test_a_mixed_project_counts_every_outcome_and_level_from_the_joined_rows(harness, icd_catalog):
    practice, project, notes = await mixed_project(harness, icd_catalog)

    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()
    page = (await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)).json()

    figures = detail["figures"]
    assert tuple(figures[name] for name in COUNTED) == (7, 6, 1, 0, 2, 3, 1, 2, 3, 2)
    assert page["total"] == 7
    assert levels(page) == {
        notes[HIGHER]: ("billed_higher", "99215", "99214", None, "99214"),
        notes[CORRECT]: ("level_correct", "99215", "99215", None, "99215"),
        notes[LOWER]: ("billed_lower", "99213", "99214", None, "99213"),
        notes[MODIFIER]: ("missing_modifier", "99215", "99215", None, None),
        notes[AUDITED]: ("level_correct", "99215", "99214", "99215", None),
        notes[OTHER_FAMILY]: ("billed_lower", "99309", "99309", "99306", None),
        notes[UNREAD]: (None, "99215", None, None, None),
    }


async def test_a_mixed_project_files_and_filters_its_notes_by_month_and_outcome(harness, icd_catalog):
    practice, project, notes = await mixed_project(harness, icd_catalog)
    path = f"/api/audits/{project}/notes"

    months = (await harness.client.get(f"{path}/folders", headers=practice.admin)).json()
    correct = await harness.client.get(f"{path}/folders", headers=practice.admin, params={"outcome": "level_correct"})
    lower = (await harness.client.get(path, headers=practice.admin, params={"outcome": "billed_lower"})).json()
    june = (await harness.client.get(path, headers=practice.admin, params={"folder": "2025-06"})).json()

    assert months == {"folders": [folder(OCTOBER, 6, 1, 1, 3), folder(JUNE_2025, 1, 0, 1, 0)]}
    assert correct.json() == {"folders": [folder(OCTOBER, 3, 0, 0, 3)]}
    assert (lower["total"], set(levels(lower))) == (2, {notes[LOWER], notes[OTHER_FAMILY]})
    assert (june["total"], set(levels(june))) == (1, {notes[OTHER_FAMILY]})
    assert notes[VOIDED] not in levels((await harness.client.get(path, headers=practice.admin)).json())
