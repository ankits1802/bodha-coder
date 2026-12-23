import io
from datetime import timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import func, select, update

from app.codes import em
from app.core.db import SessionFactory, violated_constraint
from app.core.deps import ProviderActor
from app.core.errors import Conflict, Unavailable
from app.models import AddendumRequest, ApprovedClaim, Note, NoteText, ProviderAttestation, utcnow
from app.models.review_audit import ONE_LEVEL_ANSWER
from app.services.attestations import ALREADY_ANSWERED, LEVEL_ATTESTATION, Statement, record_attestation
from app.services.reminders import expire_requests
from tests.api.inbox_helpers import entries, inbox_of
from tests.api.review_helpers import (
    REVIEW_SETTINGS,
    access_rows,
    approve,
    decide,
    keep_i10_with_reason,
    note_detail,
    provider_requests,
    provider_session,
    provider_signature,
    review_settings,
    send_next_morning_reminders,
    text_only_provider,
    texts_off,
    turn_on_level_confirmation,
)
from tests.api.round_helpers import group_view, level_requests, orange_notes
from tests.builders import DOCUMENTED, invite_member, reviewed_note, sign_in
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
        "steps": ["99213", "99214", "99215"],
    }
    assert level["level_rows"] is None
    assert level["fixes"] == [
        {"kind": "visit_level", "text": None, "element": element, "section": "missing", "detail": None, "listing": None}
        for element in ("problems", "data", "risk")
    ]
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


async def test_a_note_is_approved_when_the_request_cannot_be_emailed_and_the_daily_message_asks_later(
    harness, icd_catalog, monkeypatch
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200
    await keep_i10_with_reason(harness, practice, note_id)
    before = len(harness.messenger.sent)

    async def down(*_, **__):
        raise Unavailable("the mail service did not answer")

    with monkeypatch.context() as outage:
        outage.setattr(harness.messenger, "email", down)
        outage.setattr(harness.messenger, "sms", down)
        approved = await approve(harness, practice, note_id)
    assert approved.status_code == 200 and approved.json() == {"status": "approved"}
    assert len(harness.messenger.sent) == before

    assert await send_next_morning_reminders(harness) == 1
    assert len(harness.messenger.sent) == before + 1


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


async def test_the_gap_questions_after_an_addendum_are_sent_by_bodha_and_answer_to_the_asker(harness, icd_catalog):
    practice, note_id, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)
    assert (await _answer(harness, provider, (await _level(harness, provider))["id"], "addendum")).status_code == 200

    async with SessionFactory() as db:
        level, gaps = (await db.scalars(select(AddendumRequest).order_by(AddendumRequest.created_at))).all()
        lapsed = update(AddendumRequest).where(AddendumRequest.id == gaps.id)
        await db.execute(lapsed.values(expires_at=utcnow() - timedelta(minutes=1)))
        await db.commit()
        assert await expire_requests(db, harness.messenger) == 1
    shown = {row["id"]: row for row in (await note_detail(harness, practice, note_id))["requests"]}
    packet = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)
    pages = PdfReader(io.BytesIO(packet.content)).pages
    text = " ".join(" ".join((page.extract_text() or "").split()) for page in pages)
    inbox = entries(await inbox_of(harness, practice.admin))

    assert (gaps.sent_by, gaps.follows_request_id, level.follows_request_id) == (None, level.id, None)
    assert (shown[gaps.id]["sent_by"], shown[gaps.id]["asked_by"]) == (None, level.sent_by)
    assert (shown[level.id]["sent_by"], shown[level.id]["asked_by"]) == (level.sent_by, level.sent_by)
    assert "by Bodha, after the request from Practice Admin" in text
    assert ("request_expired", "Bodha", note_id, {"purpose": "questions"}) in inbox
    assert harness.messenger.sent[-1][0] == "admin@lakeside.example.com"


async def test_a_change_named_accept_only_offers_and_takes_only_accept(harness, icd_catalog, monkeypatch):
    monkeypatch.setattr(em, "ACCEPT_ONLY_LEVEL_CHANGES", frozenset({("99215", "99214")}))
    practice, note_id, link = await _approved_and_asked(harness, icd_catalog)
    mailed = harness.messenger.sent[-1][1].splitlines()
    findings = (await note_detail(harness, practice, note_id))["findings"]
    provider = await provider_session(harness, link)
    level = await _level(harness, provider)
    async with SessionFactory() as db:
        stored = await db.get_one(AddendumRequest, level["id"])

    refused = await _answer(harness, provider, level["id"], "addendum")
    accepted = await _answer(harness, provider, level["id"], "accept")

    assert level["level_change"]["answers"] == ["accept"]
    assert [item["key"] for item in findings if item["key"].startswith("level:")] == []
    assert level["fixes"] == []
    assert "Visit 1 · Visit level to confirm" in mailed
    assert stored.questions[0]["options"] == ["Accept the approved level"]
    assert (refused.status_code, refused.json()["message"]) == (422, "answer accept")
    assert accepted.json() == {"status": "answered", "answer": "accept"}
    assert [row.answer for row in await _attestations()] == ["accept"]


async def test_disagreeing_is_no_longer_an_answer(harness, icd_catalog):
    _, _, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)
    level_id = (await _level(harness, provider))["id"]

    refused = await harness.client.post(
        LEVEL_PATH, headers=provider, json={"request_id": level_id, "answer": "disagree", "confirmed": True}
    )
    raising = await _answer(harness, provider, level_id, "approve")

    assert (refused.status_code, raising.status_code) == (422, 422)


async def test_a_visit_level_request_keeps_one_answer_even_past_the_open_check(harness, icd_catalog):
    _, _, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)
    level_id = (await _level(harness, provider))["id"]
    assert (await _answer(harness, provider, level_id, "accept")).status_code == 200

    again = await _answer(harness, provider, level_id, "addendum")
    [first] = await _attestations()
    actor = ProviderActor(first.provider_id, first.practice_id, None, None, None, utcnow())
    async with SessionFactory() as db:
        request = await db.get_one(AddendumRequest, level_id)
        with pytest.raises(Conflict, match=ALREADY_ANSWERED) as refused:
            await record_attestation(db, actor, request, Statement(LEVEL_ATTESTATION, first.shown, "addendum", None))
        still_usable = await db.scalar(select(func.count()).select_from(ProviderAttestation))

    assert (again.status_code, again.json()["message"]) == (409, ALREADY_ANSWERED)
    assert violated_constraint(refused.value.__cause__) == ONE_LEVEL_ANSWER
    assert still_usable == 1
    assert [row.answer for row in await _attestations()] == ["accept"]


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


async def _asked_for_a_higher_level(harness, icd_catalog):
    practice, [note_id] = await orange_notes(harness, icd_catalog, 1, ask_raise_approval=True)
    assert (await decide(harness, practice, note_id, {"choices": {"em": "accept"}})).status_code == 200
    assert (await approve(harness, practice, note_id)).status_code == 200
    return practice, note_id


async def test_a_higher_level_reached_by_editing_the_billed_codes_still_asks_the_provider(harness, icd_catalog):
    practice, [note_id] = await orange_notes(harness, icd_catalog, 1, ask_raise_approval=True)
    body = {"codes": "99214, I10, E11.9, N18.30", "reason": DOCUMENTED}

    edited = await harness.client.put(f"/api/notes/{note_id}/billed-codes", headers=practice.admin, json=body)

    assert edited.status_code == 200, edited.text
    assert edited.json()["note"]["level_group"] == "level_correct"
    assert (await group_view(harness, practice))["waiting"] == 0
    assert (await approve(harness, practice, note_id)).status_code == 200
    [request] = await level_requests()
    assert request.questions[0]["direction"] == "raise"
    assert request.questions[0]["text"].splitlines()[1:] == ["Billed level: 99213", "Approved level: 99214"]
    [row] = (await harness.client.get("/api/billing", headers=practice.admin)).json()["items"]
    assert row["held"] is True


async def test_a_provider_who_cannot_be_reached_is_not_asked_and_the_lower_level_goes_on(
    harness, icd_catalog, monkeypatch
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200
    await keep_i10_with_reason(harness, practice, note_id)
    texts_off(monkeypatch)
    await text_only_provider(practice.provider_id)

    approved = await approve(harness, practice, note_id)

    assert approved.status_code == 200, approved.text
    assert await level_requests() == []
    assert "provider not asked: no contact on file" in [row["action"] for row in await access_rows(harness, practice)]


async def test_the_providers_keep_bills_the_billed_level_when_the_note_is_approved_again(harness, icd_catalog):
    practice, note_id = await _asked_for_a_higher_level(harness, icd_catalog)
    provider = await provider_session(harness, harness.messenger.last_fragment())

    kept = await _answer(harness, provider, (await _level(harness, provider))["id"], "keep")

    assert kept.status_code == 200, kept.text
    detail = await note_detail(harness, practice, note_id)
    visit = next(item for item in detail["findings"] if item["kind"] == "em")
    assert (detail["note"]["status"], visit["choice"]) == ("ready", "keep")
    assert (await approve(harness, practice, note_id)).status_code == 200
    assert len(await level_requests()) == 1
    async with SessionFactory() as db:
        latest = await db.scalar(select(ApprovedClaim).order_by(ApprovedClaim.revision.desc()).limit(1))
    assert latest.content["em"]["code"] == "99213"


async def test_the_providers_keep_restores_the_billed_code_a_coder_edited(harness, icd_catalog):
    practice, [note_id] = await orange_notes(harness, icd_catalog, 1, ask_raise_approval=True)
    body = {"codes": "99214, I10, E11.9, N18.30", "reason": DOCUMENTED}
    edited = await harness.client.put(f"/api/notes/{note_id}/billed-codes", headers=practice.admin, json=body)
    assert edited.status_code == 200, edited.text
    assert (await approve(harness, practice, note_id)).status_code == 200
    provider = await provider_session(harness, harness.messenger.last_fragment())

    kept = await _answer(harness, provider, (await _level(harness, provider))["id"], "keep")

    assert kept.status_code == 200, kept.text
    detail = await note_detail(harness, practice, note_id)
    visit = next(item for item in detail["findings"] if item["kind"] == "em")
    assert (detail["note"]["status"], visit["action"]) == ("ready", "raise")
    assert (visit["code_before"], visit["code_after"], visit["choice"]) == ("99213", "99214", "keep")
    assert (await approve(harness, practice, note_id)).status_code == 200
    assert len(await level_requests()) == 1
    async with SessionFactory() as db:
        latest = await db.scalar(select(ApprovedClaim).order_by(ApprovedClaim.revision.desc()).limit(1))
    assert [code["code"] for code in latest.content["codes"]] == ["99213", "I10", "E11.9", "N18.30"]


async def test_closing_a_practice_reopens_a_higher_level_still_waiting_on_the_provider(harness, icd_catalog):
    practice, note_id = await _asked_for_a_higher_level(harness, icd_catalog)
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    path = f"/api/hq/practices/{practice.id}"
    await harness.client.patch(path, headers=hq, json={"status": "ended"})

    closed = await harness.client.post(f"{path}/close", headers=hq, json={"confirm_name": "Lakeside"})

    assert closed.status_code == 204, closed.text
    [request] = await level_requests()
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
    assert (request.status, note.status, note.approved_by) == ("cancelled", "ready", None)


async def test_the_approver_is_told_after_the_answer_is_stored(harness, icd_catalog, monkeypatch):
    _, _, link = await _approved_and_asked(harness, icd_catalog)
    provider = await provider_session(harness, link)
    level = await _level(harness, provider)
    send, stored = harness.messenger.email, []

    async def send_and_look(to: str, **mail) -> None:
        stored.append(len(await _attestations()))
        await send(to, **mail)

    monkeypatch.setattr(harness.messenger, "email", send_and_look)

    assert (await _answer(harness, provider, level["id"], "addendum")).status_code == 200
    assert stored == [1]
