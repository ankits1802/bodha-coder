import json

from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import AccessLog, Note
from app.models.quality import AuditCoderLevel, AuditProject
from app.services.audit_projects import CLOSED_PROJECT
from app.services.audit_uploads import OTHER_PROVIDER
from tests.api.audit_helpers import (
    PROJECT_NAME,
    file_for,
    new_project,
    project_id,
    read_audit_note,
    upload_into,
)
from tests.builders import backdate_closure, invite_member, practice_with_provider, sign_in
from tests.fakes import NOTE_TEXT, text_pdf

CODER_EMAIL = "coder@lakeside.example.com"
COMPLIANCE_EMAIL = "compliance@lakeside.example.com"
NURSING_99310 = "99310, I10"
NURSING_99309 = "99309, I10"


async def _member(harness, practice, email: str, role: str) -> dict[str, str]:
    await invite_member(harness, practice, name="Casey Morgan", email=email, role=role)
    return await sign_in(harness.client, email, secret_box=practice.secrets)


async def test_admins_coders_and_compliance_run_projects_and_other_roles_are_refused(harness):
    practice = await practice_with_provider(harness)
    compliance = await _member(harness, practice, COMPLIANCE_EMAIL, "compliance")
    coder = await _member(harness, practice, CODER_EMAIL, "coder")
    biller = await _member(harness, practice, "biller@lakeside.example.com", "biller")

    made = await new_project(harness, practice, codes=["99310"])
    by_compliance = await new_project(harness, practice, headers=compliance)
    by_coder = await new_project(harness, practice, headers=coder)
    refused = await new_project(harness, practice, headers=biller)

    assert made.status_code == 200, made.text
    project = made.json()
    assert (project["name"], project["provider_name"], project["billed_codes"]) == (
        PROJECT_NAME,
        "Elena Varga",
        ["99310"],
    )
    assert (project["status"], project["state"], project["figures"]["total"]) == ("open", "empty", 0)
    assert (by_compliance.status_code, by_coder.status_code) == (200, 200)
    assert refused.status_code == 403
    assert (await harness.client.get("/api/audits", headers=biller)).status_code == 403
    listed = (await harness.client.get("/api/audits", headers=compliance)).json()
    assert (listed["totals"]["projects"], len(listed["projects"])) == (3, 3)
    assert len((await harness.client.get("/api/audits", headers=coder)).json()["projects"]) == 3
    review = await harness.client.get(f"/api/audits/{project['id']}/review", headers=coder)
    assert (review.status_code, review.json()["name"], review.json()["audited"]) == (200, PROJECT_NAME, 0)
    for path in ("", "/notes", "/report"):
        assert (await harness.client.get(f"/api/audits/{project['id']}{path}", headers=coder)).status_code == 200
        assert (await harness.client.get(f"/api/audits/{project['id']}{path}", headers=biller)).status_code == 403
    assert (await harness.client.get(f"/api/audits/{project['id']}/review", headers=biller)).status_code == 403


async def test_a_project_refuses_backwards_dates_diagnosis_codes_and_another_practices_provider(harness):
    practice = await practice_with_provider(harness)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")

    backwards = await new_project(harness, practice, starts_on="2026-05-02", ends_on="2026-05-01")
    diagnosis = await new_project(harness, practice, codes=["I10"])
    stranger = await harness.client.post(
        "/api/audits",
        headers=practice.admin,
        json={
            "name": "Elsewhere",
            "provider_id": harbor.provider_id,
            "starts_on": "2026-01-01",
            "ends_on": "2026-02-01",
        },
    )

    assert (backwards.status_code, diagnosis.status_code, stranger.status_code) == (422, 422, 404)
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count(AuditProject.id))) == 0


async def test_files_outside_the_billed_codes_are_left_out_and_counted_and_the_rest_join_the_project(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice, codes=["99310"])
    kept, outside = file_for(1, NURSING_99310), file_for(2, NURSING_99309)

    uploaded = await upload_into(harness, practice, project, {kept: NURSING_99310, outside: NURSING_99309})

    assert uploaded.status_code == 200, uploaded.text
    assert (uploaded.json()["accepted"], uploaded.json()["outside_codes"]) == ([kept], [outside])
    async with SessionFactory() as db:
        notes = (await db.execute(select(Note.file_name, Note.project_id, Note.provider_id))).all()
    assert notes == [(kept, project, practice.provider_id)]


async def test_a_project_takes_only_its_own_provider_and_only_from_someone_who_runs_audits(harness):
    practice = await practice_with_provider(harness)
    biller = await _member(harness, practice, "biller@lakeside.example.com", "biller")
    other = await harness.client.post(
        "/api/providers",
        headers=practice.admin,
        json={
            "name": "Noor Haddad",
            "credential": "MD",
            "npi": "1245319599",
            "place_code": "11",
            "email": "haddad@clinic.example.com",
        },
    )
    assert other.status_code == 200, other.text
    project = await project_id(harness, practice)
    name = file_for(1)

    from_biller = await upload_into(harness, practice, project, {name: "99213"}, headers=biller)
    detail = {"provider_id": other.json()["id"], "billed": "99213"}
    elsewhere = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "service_date": "2026-10-14",
            "place_code": "11",
            "visit_type": "Established patient",
            "project_id": project,
            "details": json.dumps([detail]),
        },
        files=[("files", (name, text_pdf(NOTE_TEXT), "application/pdf"))],
    )

    assert from_biller.status_code == 403
    assert (elsewhere.status_code, OTHER_PROVIDER in elsewhere.json()["message"]) == (422, True)
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count(Note.id))) == 0


async def test_a_closed_project_takes_no_more_notes_and_closing_is_recorded(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    closed = await harness.client.post(f"/api/audits/{project}/close", headers=practice.admin)
    again = await upload_into(harness, practice, project, {file_for(1): "99213"})

    assert (closed.json()["status"], closed.json()["state"]) == ("closed", "closed")
    assert (again.status_code, again.json()["error"], again.json()["message"]) == (
        409,
        "project_closed",
        CLOSED_PROJECT,
    )
    async with SessionFactory() as db:
        actions = set((await db.scalars(select(AccessLog.action))).all())
    assert {"created bulk audit project", "closed bulk audit project"} <= actions


async def test_a_purged_practice_takes_its_projects_and_coder_levels_with_it(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    note_id = await read_audit_note(harness, practice, icd_catalog, project, 1)
    file = ("coder.csv", f"file name,code\n{file_for(1)},99214\n".encode(), "text/csv")
    imported = await harness.client.post(
        f"/api/audits/{project}/coder-levels", headers=practice.admin, files=[("file", file)]
    )
    assert imported.json()["matched"] == 1
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    path = f"/api/hq/practices/{practice.id}"
    await harness.client.patch(path, headers=hq, json={"status": "ended"})
    assert (
        await harness.client.post(f"{path}/close", headers=hq, json={"confirm_name": "Lakeside"})
    ).status_code == 204
    await backdate_closure(practice.id, 2558)

    purged = await harness.client.post(f"{path}/purge", headers=hq, json={"confirm_name": "Lakeside"})

    assert purged.status_code == 200, purged.text
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count(AuditProject.id))) == 0
        assert await db.scalar(select(func.count(AuditCoderLevel.id))) == 0
        assert await db.get(Note, note_id) is None
