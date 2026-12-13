from sqlalchemy import func, select, update

from app.core.db import SessionFactory
from app.models import ApprovedClaim, Note
from app.models.quality import AuditVerdict
from app.models.review_rounds import AGREED
from app.services.round_members import samples_to_check
from tests.api.audit_helpers import project_id, read_audit_note, stored_note
from tests.api.quality_helpers import LOWER_BILLED, matching_report, raise_report, read_note
from tests.api.review_helpers import review_settings
from tests.api.round_helpers import GREEN, ORANGE, ROUNDS, approve_round, check_all, draw, group_view, level_requests
from tests.builders import adopt_signature, invite_member, practice_with_provider, sign_in


async def _project_notes(harness, icd_catalog, practice, project: str, *, indexes, report=None, **rest) -> list[str]:
    return [
        await read_audit_note(
            harness, practice, icd_catalog, project, index, report=report or matching_report(), **rest
        )
        for index in indexes
    ]


async def _member(harness, practice, role: str) -> dict[str, str]:
    email = f"{role}@lakeside.example.com"
    await invite_member(harness, practice, name=f"Casey {role.title()}", email=email, role=role)
    return await sign_in(harness.client, email, secret_box=practice.secrets)


async def _verdicts() -> list[AuditVerdict]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(AuditVerdict).order_by(AuditVerdict.note_id))).all())


async def test_a_project_round_holds_only_its_own_notes_and_the_regular_round_none_of_them(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    regular = [await read_note(harness, practice, icd_catalog, index, matching_report()) for index in (1, 2)]
    project = await project_id(harness, practice)
    audited = await _project_notes(
        harness,
        icd_catalog,
        practice,
        project,
        indexes=(
            3,
            4,
        ),
    )

    ours = await draw(harness, practice, GREEN)
    theirs = await draw(harness, practice, {**GREEN, "project_id": project})

    assert sorted(sample["note_id"] for sample in ours["samples"]) == sorted(regular)
    assert sorted(sample["note_id"] for sample in theirs["samples"]) == sorted(audited)
    assert (await group_view(harness, practice))["round"]["id"] == ours["id"]
    scoped = await harness.client.get(f"{ROUNDS}/level_correct", headers=practice.admin, params={"project_id": project})
    assert (scoped.json()["round"]["id"], scoped.json()["project_id"]) == (theirs["id"], project)
    async with SessionFactory() as db:
        assert (await samples_to_check(db, practice.id))["level_correct"] == 2
        assert (await samples_to_check(db, practice.id, project_id=project))["level_correct"] == 2


async def test_approving_a_project_round_records_round_verdicts_and_no_claims(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    notes = await _project_notes(
        harness,
        icd_catalog,
        practice,
        project,
        indexes=(
            1,
            2,
        ),
    )
    round_ = await draw(harness, practice, {**GREEN, "project_id": project})
    await check_all(harness, practice, round_)

    outcome = await approve_round(harness, practice, round_["id"])

    assert (sorted(outcome["approved"]), outcome["skipped"], outcome["more"]) == (sorted(notes), [], False)
    verdicts = await _verdicts()
    assert [(row.reason, row.round_id, row.visit_code) for row in verdicts] == [("round", round_["id"], "99215")] * 2
    assert {(await stored_note(note_id)).status for note_id in notes} == {"audited"}
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count(ApprovedClaim.id))) == 0


async def test_a_billed_lower_project_round_audits_at_bodhas_level_without_asking_the_provider(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await review_settings(harness, practice, ask_raise_approval=True)).status_code == 200
    project = await project_id(harness, practice)
    notes = await _project_notes(
        harness, icd_catalog, practice, project, indexes=(1, 2), report=raise_report(), billed=LOWER_BILLED
    )
    round_ = await draw(harness, practice, {**ORANGE, "project_id": project})
    await check_all(harness, practice, round_)

    outcome = await approve_round(harness, practice, round_["id"])

    assert sorted(outcome["approved"]) == sorted(notes)
    assert [row.visit_code for row in await _verdicts()] == ["99214", "99214"]
    assert await level_requests() == []


async def test_a_coder_reviews_a_project_while_other_roles_and_practices_are_refused(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    [note_id] = await _project_notes(harness, icd_catalog, practice, project, indexes=(1,))
    coder = await _member(harness, practice, "coder")
    cdi = await _member(harness, practice, "cdi")
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    await adopt_signature(harness.client, coder, name="Casey Coder")

    queue = await harness.client.get("/api/notes", headers=coder, params={"project_id": project})
    drawn = await harness.client.post(ROUNDS, headers=coder, json={**GREEN, "project_id": project})
    confirmed = await harness.client.post(f"/api/notes/{note_id}/approve", headers=coder)

    assert [item["id"] for item in queue.json()["items"]] == [note_id]
    assert drawn.status_code == 200, drawn.text
    assert (confirmed.status_code, confirmed.json()) == (200, {"status": "audited"})
    assert (await harness.client.get("/api/notes", headers=cdi, params={"project_id": project})).status_code == 403
    stranger = await harness.client.get("/api/notes", headers=harbor.admin, params={"project_id": project})
    assert stranger.status_code == 404
    regular = await harness.client.get("/api/notes", headers=coder)
    assert regular.json()["items"] == []


async def test_the_project_review_counts_its_lanes_round_and_audited_notes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    correct = await _project_notes(
        harness,
        icd_catalog,
        practice,
        project,
        indexes=(
            1,
            2,
        ),
    )
    higher = await read_audit_note(harness, practice, icd_catalog, project, 3)
    await draw(harness, practice, {**GREEN, "project_id": project})
    await harness.client.post(f"/api/notes/{higher}/approve", headers=practice.admin)

    review = (await harness.client.get(f"/api/audits/{project}/review", headers=practice.admin)).json()

    assert (review["lanes"]["approve"]["total"], review["lanes"]["coder"]["total"], review["audited"]) == (2, 0, 1)
    assert review["groups"]["level_correct"]["total"] == 2
    green = next(item for item in review["rounds"] if item["level_group"] == "level_correct")
    assert (green["status"], green["notes"], green["samples"], green["checked"]) == ("checking", 2, 2, 0)
    assert len(correct) == 2


async def test_reading_failed_notes_again_stays_within_the_project_asked_for(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    regular = await read_note(harness, practice, icd_catalog, 1, matching_report())
    project = await project_id(harness, practice)
    [audited] = await _project_notes(harness, icd_catalog, practice, project, indexes=(2,))
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id.in_([regular, audited])).values(status="failed"))
        await db.commit()

    scoped = await harness.client.post("/api/notes/retry", headers=practice.admin, json={"project_id": project})
    unscoped = await harness.client.post("/api/notes/retry", headers=practice.admin, json={})

    assert (scoped.json(), unscoped.json()) == ({"queued": [audited]}, {"queued": [regular]})


async def test_a_sample_checked_as_right_counts_in_the_project_round_only(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    await _project_notes(
        harness,
        icd_catalog,
        practice,
        project,
        indexes=(
            1,
            2,
        ),
    )
    round_ = await draw(harness, practice, {**GREEN, "project_id": project})

    view = await check_all(harness, practice, round_)

    assert (view["project_id"], view["round"]["status"]) == (project, "approvable")
    assert all(sample["result"] == AGREED for sample in view["round"]["samples"])
