from datetime import timedelta

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, ApprovedClaim, NoteText, ProviderAttestation, utcnow
from app.services.attestations import LEVEL_ATTESTATION
from app.services.reminders import expire_requests
from tests.api.review_helpers import (
    REVIEW_SETTINGS,
    access_rows,
    approve,
    keep_i10_with_reason,
    note_detail,
    provider_requests,
    provider_session,
    provider_signature,
    review_settings,
    turn_on_level_confirmation,
)
from tests.builders import invite_member, reviewed_note, sign_in
from tests.em_reports import MARISOL_QUOTES

LEVEL_PATH = "/api/respond/level-change"
SHOWN = "\n".join(
    [
        "Visit of 25 Nov 2026",
        "Billed level: 99215",
        "Approved level: 99214",
        "Evidence from the note:",
        *(f"“{quote}”" for quote in MARISOL_QUOTES),
    ]
)


async def _approved_and_asked(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200
    await keep_i10_with_reason(harness, practice, note_id)
    assert (await approve(harness, practice, note_id)).status_code == 200
    return practice, note_id, harness.messenger.last_fragment()


async def _level(harness, provider) -> dict:
    [level] = [item for item in await provider_requests(harness, provider) if item["purpose"] == "level_change"]
    return level


async def _answer(harness, provider, level_id: str, answer: str):
    body = {
        "request_id": level_id,
        "answer": answer,
        "confirmed": True,
        "attestation": LEVEL_ATTESTATION,
        "signature_id": await provider_signature(harness, provider),
    }
    return await harness.client.post(LEVEL_PATH, headers=provider, json=body)


async def _attestations() -> list[ProviderAttestation]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(ProviderAttestation).order_by(ProviderAttestation.created_at))).all())


async def test_only_admins_change_the_settings_and_the_percentages_are_bounded(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Cora Coder", email="cora@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "cora@lakeside.example.com")

    refused = await harness.client.put("/api/practice/review-settings", headers=coder, json=REVIEW_SETTINGS)
    saved = await review_settings(harness, practice, sample_percent_correct=2, sample_pass_percent=90)
    too_strict = await review_settings(harness, practice, sample_pass_percent=40)
    too_many = await review_settings(harness, practice, sample_percent_lower=101)

    assert refused.status_code == 403
    assert saved.json() == {**REVIEW_SETTINGS, "sample_percent_correct": 2, "sample_pass_percent": 90}
    assert (too_strict.status_code, too_many.status_code) == (422, 422)


async def test_a_lower_level_is_held_until_the_provider_accepts_it(harness, icd_catalog):
    practice, note_id, link = await _approved_and_asked(harness, icd_catalog)
    assert "Reyes" not in harness.messenger.sent[-1][1]
    [row] = (await harness.client.get("/api/billing", headers=practice.admin)).json()["items"]
    assert row["held"] is True
    provider = await provider_session(harness, link)

    level = await _level(harness, provider)
    assert level["level_change"] == {
        "billed": "99215",
        "approved": "99214",
        "shown": SHOWN,
        "direction": "lower",
        "answers": ["accept", "addendum"],
    }
    answered = await _answer(harness, provider, level["id"], "accept")

    assert answered.json() == {"status": "answered", "answer": "accept"}
    [statement] = await _attestations()
    async with SessionFactory() as db:
        texts = list((await db.scalars(select(NoteText.id).where(NoteText.note_id == note_id))).all())
        snapshot = await db.scalar(select(ApprovedClaim.id))
    assert (statement.answer, statement.shown, statement.text_revision_ids) == ("accept", SHOWN, texts)
    assert statement.approved_claim_id == snapshot
    assert (await note_detail(harness, practice, note_id))["note"]["status"] == "approved"
    assert (await harness.client.post("/api/billing/export", headers=practice.admin, json={})).status_code == 200


async def test_an_addendum_reopens_the_note_and_asks_the_gap_questions(harness, icd_catalog):
    practice, note_id, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)

    chosen = await _answer(harness, provider, (await _level(harness, provider))["id"], "addendum")

    assert chosen.status_code == 200, chosen.text
    detail = await note_detail(harness, practice, note_id)
    assert (detail["note"]["status"], detail["note"]["lane"]) == ("ready", "provider")
    async with SessionFactory() as db:
        requests = list((await db.scalars(select(AddendumRequest).order_by(AddendumRequest.created_at))).all())
    assert [(item.purpose, item.status) for item in requests] == [("level_change", "answered"), ("questions", "sent")]
    assert requests[1].hold_claim and requests[1].questions
    to, body = harness.messenger.sent[-1]
    assert to == "admin@lakeside.example.com" and f"/notes/{note_id}" in body and "Reyes" not in body
    actions = [row["action"] for row in await access_rows(harness, practice)]
    assert "chose to add an addendum" in actions and "reopened after the provider's answer" in actions


async def test_disagreeing_is_no_longer_an_answer(harness, icd_catalog):
    _, _, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)
    level_id = (await _level(harness, provider))["id"]

    refused = await harness.client.post(
        LEVEL_PATH, headers=provider, json={"request_id": level_id, "answer": "disagree", "confirmed": True}
    )
    raising = await _answer(harness, provider, level_id, "approve")

    assert (refused.status_code, raising.status_code) == (422, 422)


async def test_an_unanswered_lower_level_bills_at_the_level_the_coder_approved(harness, icd_catalog):
    practice, _, _ = await _approved_and_asked(harness, icd_catalog)
    async with SessionFactory() as db:
        await db.execute(update(AddendumRequest).values(expires_at=utcnow() - timedelta(minutes=1)))
        await db.commit()
        assert await expire_requests(db, harness.messenger) == 1

    [row] = (await harness.client.get("/api/billing", headers=practice.admin)).json()["items"]
    assert row["held"] is False


async def test_a_practice_that_turns_the_step_off_asks_nobody(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    sent_before = len(harness.messenger.sent)
    await keep_i10_with_reason(harness, practice, note_id)

    assert (await approve(harness, practice, note_id)).status_code == 200

    assert len(harness.messenger.sent) == sent_before
    setup = (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()
    assert setup["review"] == {**REVIEW_SETTINGS, "ask_lower_acceptance": False}
