from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import CodeSet, Note
from app.services import auto_approval, placement
from app.services.auto_approval import auto_approve_eligible
from app.services.finding import Finding
from tests.api.quality_helpers import matching_report, read_note, seed_audit, user_id, verified_matching_report
from tests.builders import FILE_NAME, practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT

ADMIN_EMAIL = "admin@lakeside.example.com"
RAISE = Finding("em", "em", "raise", "Office visit", "", "99214", "99215", default_choice="keep")


async def _auto_approving(harness, practice, note_id: str, monkeypatch) -> None:
    await seed_audit(note_id, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)


async def _eligible_note(harness, icd_catalog, monkeypatch) -> str:
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, matching_report())
    await _auto_approving(harness, practice, note_id, monkeypatch)
    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is True
    return note_id


async def test_a_note_with_a_suggested_raise_is_never_approved_by_bodha(harness, icd_catalog, monkeypatch):
    note_id = await _eligible_note(harness, icd_catalog, monkeypatch)
    stored = placement.current_findings

    async def with_raise(db, note):
        return [RAISE, *[item for item in await stored(db, note) if item.kind != "em"]]

    monkeypatch.setattr(placement, "current_findings", with_raise)
    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is False


async def test_a_note_with_a_pattern_risk_is_never_approved_by_bodha(harness, icd_catalog, monkeypatch):
    note_id = await _eligible_note(harness, icd_catalog, monkeypatch)
    stored = placement.current_findings

    for source in ("copied_text", "repeat_visit", "outside_ai"):
        risk = Finding(
            "audit_risk", f"{source}:1", "info", "Seen again", "", severity="Medium", detail={"source": source}
        )

        async def with_risk(db, note, risk=risk):
            return [*await stored(db, note), risk]

        monkeypatch.setattr(placement, "current_findings", with_risk)
        async with SessionFactory() as db:
            assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is False


async def test_a_note_whose_billed_codes_were_edited_is_never_approved_by_bodha(harness, icd_catalog, monkeypatch):
    note_id = await _eligible_note(harness, icd_catalog, monkeypatch)
    async with SessionFactory() as db:
        first = await db.scalar(select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == "billed"))
        db.add(
            CodeSet(
                note_id=note_id,
                kind="billed",
                revision=first.revision + 1,
                codes=first.codes,
                reason="edited",
                actor_role="coder",
            )
        )
        await db.commit()

    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is False


async def test_a_note_whose_visit_code_was_read_from_its_text_is_never_approved_or_sampled_by_bodha(
    harness, icd_catalog, monkeypatch, file_model
):
    file_model.answers[FILE_NAME] = {"billedCodes": [{"code": "99215", "quote": "CPT coded: 99215"}]}
    practice = await practice_with_provider(harness)
    uploaded = await upload_note(harness, practice, body=f"{NOTE_TEXT} CPT coded: 99215", billed="")
    assert uploaded.status_code == 200, uploaded.text
    await read_next_note(harness, icd_catalog, verified_matching_report())
    note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]
    await _auto_approving(harness, practice, note_id, monkeypatch)
    monkeypatch.setattr(auto_approval, "_needs_reading", lambda item, choices: False)

    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        assert (note.lane, note.lane_reason, note.sampleable) == ("approve", "matches", False)
        assert await auto_approve_eligible(db, note) is False

    async def never_from_the_note(db, note_id):
        return False

    monkeypatch.setattr(auto_approval, "visit_code_from_note", never_from_the_note)
    async with SessionFactory() as db:
        assert await auto_approve_eligible(db, await db.get_one(Note, note_id)) is True
