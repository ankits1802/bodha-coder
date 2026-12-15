from __future__ import annotations

import csv
import io

from sqlalchemy import select

from app.ai.contracts import ReviewReport
from app.codes.billing_codes import Code
from app.core.db import SessionFactory
from app.models import Note, User
from app.services.audit_verdicts import Verdict, record_verdict
from app.services.audit_workbook import REPORT_COLUMNS
from app.services.claim_snapshots import Approver
from tests.api.audit_helpers import new_project, read_audit_note
from tests.api.quality_helpers import matching_report
from tests.builders import Harness, Practice, practice_with_provider
from tests.em_reports import em_at

DAY_2025 = "2025-06-11"
ADMIN_EMAIL = "admin@lakeside.example.com"


def read_at(code: str) -> ReviewReport:
    em = em_at(code, "Moderate", justification="Moderate decision-making.", evidence=["A1c 8.4"])
    return matching_report().model_copy(update={"em": em})


async def confirmed_at(harness: Harness, practice: Practice, icd_catalog, project: str, case: tuple) -> str:
    index, billed, confirmed = case
    report = read_at(billed)
    note_id = await read_audit_note(
        harness, practice, icd_catalog, project, index, report=report, billed=f"{billed}, I10", day=DAY_2025
    )
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        admin = (await db.scalars(select(User).where(User.email == ADMIN_EMAIL))).one()
        codes = (Code(confirmed, "CPT"), Code("I10", "ICD-10"))
        by = Approver(admin.id, admin.name, "admin")
        await record_verdict(db, note, codes, [], by=by, verdict=Verdict("approved"))
        await db.commit()
    return note_id


async def listed(harness: Harness, practice: Practice, project: str, outcome: str) -> dict[str, float | None]:
    path = f"/api/audits/{project}/notes"
    found = (await harness.client.get(path, headers=practice.admin, params={"outcome": outcome})).json()
    return {item["id"]: item["difference"] for item in found["items"]}


async def workbook_rows(harness: Harness, practice: Practice, project: str) -> dict[str, tuple[str, str]]:
    response = await harness.client.get(f"/api/audits/{project}/report", headers=practice.admin)
    rows = list(csv.reader(io.StringIO(response.text)))
    start = rows.index(list(REPORT_COLUMNS))
    return {row[-1]: (row[6], row[10]) for row in rows[start + 1 :]}


async def test_a_confirmed_level_in_another_visit_family_is_billed_lower_or_higher_by_its_medicare_price(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)
    created = await new_project(harness, practice, starts_on="2025-01-01", ends_on="2025-12-31")
    assert created.status_code == 200, created.text
    project = created.json()["id"]
    lower = await confirmed_at(harness, practice, icd_catalog, project, (1, "99309", "99306"))
    higher = await confirmed_at(harness, practice, icd_catalog, project, (2, "99306", "99309"))
    unpriced = await confirmed_at(harness, practice, icd_catalog, project, (3, "99309", "99243"))

    figures = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()["figures"]
    by_outcome = {group: await listed(harness, practice, project, group) for group in ("billed_lower", "billed_higher")}
    workbook = await workbook_rows(harness, practice, project)

    outcomes = (figures["level_correct"], figures["billed_lower"], figures["billed_higher"])
    assert (figures["audited"], outcomes, figures["revert"], figures["unpriced"]) == (3, (0, 1, 2), 71.16, 1)
    assert by_outcome == {"billed_lower": {lower: 71.16}, "billed_higher": {higher: -71.16, unpriced: None}}
    assert workbook == {
        lower: ("Billed lower", "71.16"),
        higher: ("Billed higher", "-71.16"),
        unpriced: ("Billed higher", ""),
    }
