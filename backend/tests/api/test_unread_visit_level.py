from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from app.ai.contracts import ModelClient, ReviewInputs, ReviewOutcome, ReviewReport, Section
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, Note, Suggestion
from app.services import auto_approval
from app.services.approval import UNCONFIRMED_REFUSAL
from app.services.auto_approval import auto_approve_eligible
from app.services.review_actions import LEVEL_READ
from app.worker import process_one
from tests.api.audit_helpers import file_for, project_id, stored_note, upload_into
from tests.api.quality_helpers import matching_report, read_as, read_note, seed_audit, user_id
from tests.builders import (
    BILLED,
    DOCUMENTED,
    Harness,
    Practice,
    analysis_deps,
    patient_named,
    practice_with_provider,
    upload_note,
)
from tests.fakes import NOTE_TEXT

ADMIN_EMAIL = "admin@lakeside.example.com"
UNREAD_HEADLINE = "Visit level not read"
LEVEL_LOST: frozenset[Section] = frozenset({"em"})


@dataclass
class LevelLostReviewer:
    report: ReviewReport

    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        return ReviewOutcome(report=self.report, prompt_version="test", failed_sections=LEVEL_LOST)


def without_level(index: int) -> ReviewReport:
    return read_as(matching_report().model_copy(update={"em": None}), patient_named(index))


async def read_without_level(harness: Harness, icd_catalog, index: int) -> None:
    reviewer = LevelLostReviewer(without_level(index))
    assert await process_one(analysis_deps(harness, icd_catalog, reviewer), get_settings()) is True


async def audit_note_without_level(harness: Harness, practice: Practice, icd_catalog, project: str) -> str:
    name = file_for(1)
    uploaded = await upload_into(harness, practice, project, {name: BILLED})
    assert uploaded.status_code == 200, uploaded.text
    await read_without_level(harness, icd_catalog, 1)
    listing = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    return next(item["id"] for item in listing.json()["items"] if item["file_name"] == name)


async def queue_note_without_level(harness: Harness, practice: Practice, icd_catalog, index: int) -> str:
    uploaded = await upload_note(
        harness, practice, file_name=file_for(index), body=f"{NOTE_TEXT} Visit {index}.", billed=BILLED
    )
    assert uploaded.status_code == 200, uploaded.text
    await read_without_level(harness, icd_catalog, index)
    listing = await harness.client.get(f"/api/notes?batch={uploaded.json()['run_id']}", headers=practice.admin)
    return listing.json()["items"][0]["id"]


async def visit_suggestion(note_id: str) -> Suggestion:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        query = select(Suggestion).where(Suggestion.analysis_id == note.current_analysis_id, Suggestion.kind == "em")
        return (await db.scalars(query)).one()


async def test_an_audit_note_whose_visit_level_was_not_read_goes_to_a_coder_and_is_never_level_correct(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    note_id = await audit_note_without_level(harness, practice, icd_catalog, project)

    note = await stored_note(note_id)
    assert (note.status, note.lane, note.lane_reason, note.headline, note.level_group) == (
        "ready",
        "coder",
        "code_changes",
        UNREAD_HEADLINE,
        None,
    )
    visit = await visit_suggestion(note_id)
    assert (visit.action, visit.code_before, visit.code_after, visit.detail["level_unread"]) == (
        "review",
        "99215",
        None,
        True,
    )
    figures = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()["figures"]
    outcomes = (figures["level_correct"], figures["billed_higher"], figures["billed_lower"])
    assert (figures["read"], outcomes) == (1, (0, 0, 0))
    confirmed = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    assert (confirmed.status_code, confirmed.json()["message"]) == (409, UNCONFIRMED_REFUSAL)


async def auto_approving_practice(harness: Harness, icd_catalog, monkeypatch) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    matching = await read_note(harness, practice, icd_catalog, 1, matching_report())
    await seed_audit(matching, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, matching)) is True
    return practice, matching


async def test_automatic_approval_never_takes_a_note_whose_visit_level_was_not_read(harness, icd_catalog, monkeypatch):
    practice, _ = await auto_approving_practice(harness, icd_catalog, monkeypatch)

    note_id = await queue_note_without_level(harness, practice, icd_catalog, 2)

    note = await stored_note(note_id)
    assert (note.status, note.lane, note.headline) == ("ready", "coder", UNREAD_HEADLINE)
    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is False


async def test_a_matching_note_whose_reading_lost_the_visit_level_is_never_approved_by_bodha(
    harness, icd_catalog, monkeypatch
):
    _, matching = await auto_approving_practice(harness, icd_catalog, monkeypatch)
    async with SessionFactory() as db:
        note = await db.get_one(Note, matching)
        analysis = await db.get_one(Analysis, note.current_analysis_id)
        analysis.context = {**analysis.context, "failed_sections": ["em"]}
        await db.commit()

    async with SessionFactory() as db:
        note = await db.get_one(Note, matching)
        assert (note.lane, note.lane_reason) == ("approve", "matches")
        assert await auto_approve_eligible(db, note) is False


async def test_a_note_whose_visit_level_was_not_read_can_be_read_again(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id = await queue_note_without_level(harness, practice, icd_catalog, 1)
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert detail["analysis"]["failed_sections"] == ["em"]

    again = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)

    assert (again.status_code, again.json()) == (200, {"status": "queued"})
    async with SessionFactory() as db:
        query = select(Analysis.reason, Analysis.status).where(Analysis.note_id == note_id)
        latest = (await db.execute(query.order_by(Analysis.revision.desc()).limit(1))).one()
    assert tuple(latest) == (LEVEL_READ, "queued")


async def test_editing_the_billed_codes_keeps_an_unread_visit_level_in_front_of_the_coder(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id = await queue_note_without_level(harness, practice, icd_catalog, 1)

    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes",
        headers=practice.admin,
        json={"codes": "99214, I10, E11.9, N18.30", "reason": DOCUMENTED},
    )

    assert edited.status_code == 200, edited.text
    visit = await visit_suggestion(note_id)
    assert (visit.action, visit.code_before, visit.detail["level_unread"]) == ("review", "99214", True)
    note = await stored_note(note_id)
    assert (note.lane, note.headline, note.level_group) == ("coder", UNREAD_HEADLINE, None)
