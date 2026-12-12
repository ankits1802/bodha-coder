import csv
import io
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from app.codes.billing_codes import Code
from app.core.db import SessionFactory
from app.models import AccessLog
from app.models.quality import AuditCoderLevel
from app.services.estimates import claim_estimate
from app.services.visit_patterns import SEEN_OFTEN_VISITS
from tests.api.audit_helpers import SERVICE_DAY, file_for, project_id, read_audit_note, upload_into
from tests.api.quality_helpers import LOWER_BILLED, matching_report, raise_report, read_note
from tests.builders import invite_member, practice_with_provider, sign_in

HIGHER, CORRECT, LOWER = 1, 2, 3
CODER_EMAIL = "coder@lakeside.example.com"
NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"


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
    assert [item["id"] for item in by_code["items"]] == [notes["lower"]]
    assert await _listed() == before + 2


async def test_the_csv_report_has_a_summary_and_one_row_per_note_and_is_logged(harness, icd_catalog):
    practice, project, notes = await _three_outcomes(harness, icd_catalog)

    response = await harness.client.get(f"/api/audits/{project}/report", headers=practice.admin)

    assert (response.status_code, response.headers["content-type"].split(";")[0]) == (200, "text/csv")
    rows = list(csv.reader(io.StringIO(response.text)))
    summary = {row[1]: row[2] for row in rows if row and row[0] == "summary"}
    assert (summary["notes"], summary["billed_higher"], summary["billed_codes"]) == ("3", "1", "every visit")
    start = rows.index(
        ["date_of_service", "patient", "billed_level", "bodha_level", "coder_level", "difference_usd", "link_id"]
    )
    table = rows[start + 1 :]
    assert sorted(row[-1] for row in table) == sorted(notes.values())
    higher = next(row for row in table if row[-1] == notes["higher"])
    assert higher[:5] == [SERVICE_DAY, "REYES MARISOL", "99215", "99214", ""]
    async with SessionFactory() as db:
        logged = await db.scalar(select(AccessLog.detail).where(AccessLog.action == "exported bulk audit report"))
    assert logged == f"project {project}: 3 notes"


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
    assert (patient["patient_name"], patient["month"], patient["visits"]) == ("REYES MARISOL", "2026-10", 6)
    assert [visit["service_date"] for visit in patient["notes"]] == days
    assert flags["threshold"] == SEEN_OFTEN_VISITS
