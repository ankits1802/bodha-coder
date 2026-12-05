from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import CodeSet, Note
from app.services import auto_approval, placement
from app.services.auto_approval import auto_approve_eligible
from app.services.finding import Finding
from tests.api.quality_helpers import matching_report, read_note, seed_audit, user_id
from tests.builders import practice_with_provider

ADMIN_EMAIL = "admin@lakeside.example.com"
RAISE = Finding("em", "em", "raise", "Office visit", "", "99214", "99215", default_choice="keep")


async def _eligible_note(harness, icd_catalog, monkeypatch) -> str:
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, matching_report())
    await seed_audit(note_id, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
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


async def test_a_note_with_a_copied_text_or_repeat_visit_risk_is_never_approved_by_bodha(
    harness, icd_catalog, monkeypatch
):
    note_id = await _eligible_note(harness, icd_catalog, monkeypatch)
    stored = placement.current_findings

    for source in ("copied_text", "repeat_visit"):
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
