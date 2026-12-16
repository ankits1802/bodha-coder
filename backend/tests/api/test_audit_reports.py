import csv
import io
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update

from app.codes.billing_codes import Code
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import AccessLog, Note
from app.models.quality import AuditCoderLevel
from app.services.audit_workbook import COMPONENT_TEXT, REPORT_COLUMNS
from app.services.estimates import claim_estimate
from app.services.visit_patterns import SEEN_OFTEN_VISITS
from app.worker import process_one
from tests.api.audit_helpers import SERVICE_DAY, file_for, project_id, read_audit_note, stored_note, upload_into
from tests.api.quality_helpers import LOWER_BILLED, matching_report, raise_report, read_note
from tests.builders import (
    BILLED,
    DOCUMENTED,
    adopt_signature,
    analysis_deps,
    invite_member,
    practice_with_provider,
    sign_in,
)
from tests.fakes import ScriptedReviewer

HIGHER, CORRECT, LOWER = 1, 2, 3
CODER_EMAIL = "coder@lakeside.example.com"
NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
NO_CODE_SET = "Visit levels before 1 Jan 2023 follow the older E/M rules"
WORKBOOK_COMPONENTS = {"", *COMPONENT_TEXT.values()}


async def _coder(harness, practice) -> dict[str, str]:
    await invite_member(harness, practice, name="Casey Coder", email=CODER_EMAIL, role="coder")
    return await sign_in(harness.client, CODER_EMAIL, secret_box=practice.secrets)


async def test_visit_levels_by_provider_count_the_99310_share_of_regular_work_only(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    for index, billed in enumerate((NURSING_99310, NURSING_99310, NURSING_99309), start=1):
        await read_note(harness, practice, icd_catalog, index, billed=billed)
    project = await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, project, 4, billed=NURSING_99310)
    coder = await _coder(harness, practice)

    shares = await harness.client.get(
        "/api/insights/visit-levels", headers=practice.admin, params={"period": "quarter", "value": "2026-Q4"}
    )
    refused = await harness.client.get("/api/insights/visit-levels", headers=coder)

    body = shares.json()
    assert (body["period"], body["value"], body["code"]) == ("quarter", "2026-Q4", "99310")
    assert body["practice"] == {"visits": 3, "coded": 2, "share": 2 / 3}
    [row] = body["providers"]
    assert (row["provider_name"], row["visits"], row["coded"], row["standing"]) == ("Elena Varga", 3, 2, "few")
    assert [month["month"] for month in row["months"]] == ["2026-11"]
    assert refused.status_code == 403


async def _three_outcomes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    notes = {
        "higher": await read_audit_note(harness, practice, icd_catalog, project, HIGHER),
        "correct": await read_audit_note(harness, practice, icd_catalog, project, CORRECT, report=matching_report()),
        "lower": await read_audit_note(
            harness, practice, icd_catalog, project, LOWER, report=raise_report(), billed=LOWER_BILLED
        ),
    }
    return practice, project, notes


async def _listed() -> int:
    async with SessionFactory() as db:
        found = select(func.count()).select_from(AccessLog).where(AccessLog.action == "listed bulk audit notes")
        return await db.scalar(found) or 0


def _medicare(code: str) -> Decimal:
    estimate = claim_estimate((Code(code, "CPT"),), "11", date.fromisoformat(SERVICE_DAY))
    assert estimate is not None
    return estimate.total


def _cents(billed: str, bodha: str) -> str:
    return str((_medicare(bodha) - _medicare(billed)).quantize(Decimal("0.01")))


async def test_the_report_counts_each_outcome_and_the_medicare_difference_of_the_notes_billed_higher(
    harness, icd_catalog
):
    practice, project, _ = await _three_outcomes(harness, icd_catalog)

    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()

    figures = detail["figures"]
    assert (figures["total"], figures["read"], figures["unread"]) == (3, 3, 0)
    assert (figures["level_correct"], figures["billed_higher"], figures["billed_lower"]) == (1, 1, 1)
    assert figures["revert"] == float(_medicare("99215") - _medicare("99214")) > 0
    assert (detail["state"], detail["minutes_left"], detail["codes"]) == ("ready", 0, ["99213", "99215"])
    assert detail["flags"]["share"] == {
        "code": "99310",
        "project": {"visits": 0, "coded": 0, "share": None},
        "practice": {"visits": 0, "coded": 0, "share": None},
        "standing": "few",
        "months": [],
    }


async def test_the_notes_table_filters_by_outcome_and_billed_code_and_opens_to_the_reasoning(harness, icd_catalog):
    practice, project, notes = await _three_outcomes(harness, icd_catalog)
    path = f"/api/audits/{project}/notes"
    before = await _listed()

    higher = (await harness.client.get(path, headers=practice.admin, params={"outcome": "billed_higher"})).json()
    by_code = (await harness.client.get(path, headers=practice.admin, params={"code": "99213"})).json()

    [row] = higher["items"]
    assert (row["id"], row["billed"], row["bodha"], row["level_group"]) == (
        notes["higher"],
        "99215",
        "99214",
        "billed_higher",
    )
    assert row["difference"] == float(_medicare("99214") - _medicare("99215"))
    assert row["why"]["reasoning"]
    assert {level["element"] for level in row["why"]["levels"]} >= {"problems", "data", "risk"}
    assert (row["outcome"], row["audited"], row["audited_level"]) == ("billed_higher", False, None)
    assert row["why"]["checklist"] and {line["mark"] for line in row["why"]["checklist"]} <= {"yes", "not_mentioned"}
    assert [item["id"] for item in by_code["items"]] == [notes["lower"]]
    assert await _listed() == before + 2


async def _report(harness, practice, project: str) -> list[list[str]]:
    response = await harness.client.get(f"/api/audits/{project}/report", headers=practice.admin)
    assert (response.status_code, response.headers["content-type"].split(";")[0]) == (200, "text/csv")
    return list(csv.reader(io.StringIO(response.text)))


def _summary(rows: list[list[str]]) -> dict[str, str]:
    return {row[1]: row[2] for row in rows if row and row[0] == "summary"}


def _note_rows(rows: list[list[str]]) -> dict[str, list[str]]:
    start = rows.index(list(REPORT_COLUMNS))
    return {row[-1]: row for row in rows[start + 1 :]}


async def test_the_csv_report_is_the_coders_workbook_with_a_summary_and_is_logged(harness, icd_catalog):
    practice, project, notes = await _three_outcomes(harness, icd_catalog)

    rows = await _report(harness, practice, project)

    summary = _summary(rows)
    assert (summary["notes"], summary["billed_higher"], summary["billed_codes"]) == ("3", "1", "every visit")
    assert (summary["notes_failed"], summary["claims_to_revert_usd"]) == ("0", _cents("99214", "99215"))
    assert (summary["notes_audited"], summary["level_correct_percent"]) == ("0", "33.3")
    names = {note_id: (await stored_note(note_id)).patient_name for note_id in notes.values()}
    found = _note_rows(rows)
    for key, billed, bodha, status in (
        ("higher", "99215", "99214", "Billed higher"),
        ("correct", "99215", "99215", "Level correct"),
        ("lower", "99213", "99214", "Billed lower"),
    ):
        row = found[notes[key]]
        assert row[:2] == [SERVICE_DAY, names[notes[key]]]
        assert all(cell in WORKBOOK_COMPONENTS for cell in row[2:5])
        assert row[5:11] == [billed, status, f"{bodha} (not yet audited)", bodha, "", _cents(billed, bodha)]
        assert all(line.rsplit(" – ", 1)[1] in ("Yes", "Not mentioned") for line in row[12].split("; "))
    assert names[notes["higher"]] == "Reyes Marisol"
    assert _cents("99215", "99214").startswith("-")
    async with SessionFactory() as db:
        logged = await db.scalar(select(AccessLog.detail).where(AccessLog.action == "exported bulk audit report"))
    assert logged == f"project {project}: 3 notes"


async def test_the_report_uses_the_audited_level_once_a_coder_confirms_one(harness, icd_catalog):
    practice, project, notes = await _three_outcomes(harness, icd_catalog)
    coder = await _coder(harness, practice)
    await adopt_signature(harness.client, coder, name="Casey Coder")
    kept = {"choices": {"em": "keep"}, "reasons": {"em": DOCUMENTED}}
    higher = notes["higher"]
    assert (await harness.client.put(f"/api/notes/{higher}/decisions", headers=coder, json=kept)).status_code == 200

    confirmed = await harness.client.post(f"/api/notes/{higher}/approve", headers=coder)

    assert (confirmed.status_code, confirmed.json()) == (200, {"status": "audited"})
    rows = await _report(harness, practice, project)
    assert _note_rows(rows)[higher][5:11] == ["99215", "Level correct", "99215", "99214", "", "0.00"]
    summary = _summary(rows)
    assert (summary["notes_audited"], summary["level_correct"], summary["billed_higher"]) == ("1", "2", "0")
    assert (summary["claims_to_revert_usd"], summary["level_correct_percent"]) == ("0.00", "66.7")
    path = f"/api/audits/{project}/notes"
    listed = (await harness.client.get(path, headers=practice.admin, params={"outcome": "level_correct"})).json()
    assert sorted(item["id"] for item in listed["items"]) == sorted([higher, notes["correct"]])
    row = next(item for item in listed["items"] if item["id"] == higher)
    assert (row["audited"], row["audited_level"], row["outcome"], row["level_group"]) == (
        True,
        "99215",
        "level_correct",
        "billed_higher",
    )


async def test_imported_coder_levels_match_by_file_name_or_patient_and_day_and_show_agreement(harness, icd_catalog):
    practice, project, notes = await _three_outcomes(harness, icd_catalog)
    content = (
        "File name,Patient,Date of service,Code\n"
        f"{file_for(HIGHER)},,,99214\n"
        ",Jonah Pike,10/14/2026,99215\n"
        ",Someone Else,10/14/2026,99213\n"
        f"{file_for(LOWER)},,,not a code\n"
    )

    imported = await harness.client.post(
        f"/api/audits/{project}/coder-levels",
        headers=practice.admin,
        files=[("file", ("coder.csv", content.encode(), "text/csv"))],
    )

    assert imported.json() == {"rows": 4, "matched": 2, "unmatched": 1, "invalid": 1}
    figures = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()["figures"]
    assert (figures["compared"], figures["agreed"]) == (2, 2)
    async with SessionFactory() as db:
        stored = dict((await db.execute(select(AuditCoderLevel.note_id, AuditCoderLevel.code))).tuples().all())
    assert stored == {notes["higher"]: "99214", notes["correct"]: "99215"}


async def test_a_patient_seen_six_times_in_a_month_is_flagged_with_each_visit(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    days = [f"2026-10-{day:02d}" for day in range(1, SEEN_OFTEN_VISITS + 1)]
    for index, day in enumerate(days, start=1):
        name = f"{day} - REYES MARISOL - 99309 - Visit {index}.pdf"
        assert (await upload_into(harness, practice, project, {name: "99309"}, day=day)).status_code == 200
    late = "2026-11-02 - REYES MARISOL - 99309 - Visit 9.pdf"
    assert (await upload_into(harness, practice, project, {late: "99309"}, day="2026-11-02")).status_code == 200

    flags = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()["flags"]

    [patient] = flags["seen_often"]
    assert (patient["patient_name"], patient["month"], patient["visits"]) == ("Reyes Marisol", "2026-10", 6)
    assert [visit["service_date"] for visit in patient["notes"]] == days
    assert (flags["threshold"], flags["patients"]) == (SEEN_OFTEN_VISITS, 1)


async def test_a_note_that_cannot_be_read_is_reported_failed_with_its_reason_and_its_uploaded_billed_level(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    names = [file_for(1), file_for(2)]
    assert (await upload_into(harness, practice, project, dict.fromkeys(names, BILLED))).status_code == 200
    listing = (await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)).json()
    old = next(item["id"] for item in listing["items"] if item["file_name"] == names[1])
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == old).values(service_date=date(2022, 3, 14)))
        await db.commit()
    reviewer = ScriptedReviewer(matching_report())
    for _ in names:
        assert await process_one(analysis_deps(harness, icd_catalog, reviewer), get_settings()) is True

    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()
    notes = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin, params={"code": "99215"})
    report = await harness.client.get(f"/api/audits/{project}/report", headers=practice.admin)

    assert len(reviewer.calls) == 1
    assert (detail["state"], detail["figures"]["read"], detail["figures"]["failed"]) == ("incomplete", 1, 1)
    assert detail["failures"] == [{"reason": NO_CODE_SET, "notes": 1}]
    failed = next(item for item in notes.json()["items"] if item["id"] == old)
    assert (failed["status"], failed["billed"], failed["bodha"], failed["level_group"]) == (
        "failed",
        "99215",
        None,
        None,
    )
    rows = list(csv.reader(io.StringIO(report.text)))
    assert ["summary", "notes_failed", "1"] in rows
    assert ["summary", "failed_because", NO_CODE_SET, "1"] in rows
    assert next(row for row in rows if row and row[-1] == old)[2:10] == ["", "", "", "99215", "Not read", "", "", ""]
