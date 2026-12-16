import json
import re

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ProviderAttestation, ProviderMessage
from app.services.attestations import ADDENDUM_ATTESTATION, LEVEL_ATTESTATION
from tests.api.membership_helpers import access_log
from tests.api.provider_account_helpers import (
    ANSWERS,
    VARGA,
    account_signature,
    ask_questions,
    my_notes,
    provider_account,
    second_provider,
)
from tests.api.review_helpers import approve, keep_i10_with_reason, read_note_for, turn_on_level_confirmation
from tests.builders import practice_with_provider, reviewed_note

MARISOL = "2026-11-25 - REYES MARISOL - 99215 - Progress.pdf"
JONAH = "2026-11-25 - PIKE JONAH - 99215 - Progress.pdf"
PATIENT_WORDS = ("Reyes", "Marisol", "2026-11-25", "kidney", "99215")
MONEY_AND_RISK = ("$", "upcoded", "downcoded", "audit", "estimate", "impact", "Medicare")
STAFF_ROUTES = (
    ("GET", "/api/today"),
    ("GET", "/api/notes"),
    ("POST", "/api/notes/search"),
    ("POST", "/api/notes/batches/search"),
    ("POST", "/api/notes/folders/search"),
    ("GET", "/api/batches"),
    ("POST", "/api/uploads"),
    ("GET", "/api/billing"),
    ("GET", "/api/insights"),
    ("GET", "/api/team"),
    ("GET", "/api/practice/setup"),
    ("GET", "/api/providers"),
    ("GET", "/api/payers"),
    ("GET", "/api/places"),
    ("GET", "/api/plan"),
    ("GET", "/api/compliance"),
    ("GET", "/api/access-log"),
    ("POST", "/api/access-log/search"),
    ("GET", "/api/rounds/level_correct"),
    ("POST", "/api/search"),
    ("GET", "/api/auth/preferences"),
)


async def _level_request(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200
    await keep_i10_with_reason(harness, practice, note_id)
    assert (await approve(harness, practice, note_id)).status_code == 200
    return practice, note_id, provider


async def test_a_provider_account_is_refused_every_staff_route(harness):
    practice = await practice_with_provider(harness)
    provider = await provider_account(harness, practice)

    answered = {
        (method, path): (await harness.client.request(method, path, headers=provider)).status_code
        for method, path in STAFF_ROUTES
    }

    assert answered == dict.fromkeys(STAFF_ROUTES, 403)


async def test_a_provider_sees_only_their_own_open_requests(harness, icd_catalog):
    practice, mine = await reviewed_note(harness, icd_catalog)
    other = await second_provider(harness, practice)
    theirs = await read_note_for(harness, icd_catalog, other, JONAH)
    await ask_questions(harness, practice, mine)
    their_request = await ask_questions(harness, practice, theirs)
    provider = await provider_account(harness, practice)

    home = await my_notes(harness, provider)
    refused_note = await harness.client.get(f"/api/my-notes/notes/{theirs}", headers=provider)
    refused_pdf = await harness.client.get(f"/api/my-notes/requests/{their_request}/document", headers=provider)
    refused_detail = await harness.client.get(f"/api/notes/{mine}", headers=provider)

    assert (home["practice_name"], home["provider_name"]) == ("Lakeside", "Elena Varga, MD")
    assert [(row["note_id"], row["purpose"], row["questions"]) for row in home["needs_you"]] == [(mine, "questions", 1)]
    assert home["needs_you"][0]["patient"]["name"] == "Reyes Marisol"
    assert home["waiting"] == []
    assert (refused_note.status_code, refused_pdf.status_code, refused_detail.status_code) == (404, 404, 403)


async def test_a_provider_signs_an_addendum_from_their_account(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    request_id = await ask_questions(harness, practice, note_id)
    page = await harness.client.get(f"/api/my-notes/notes/{note_id}", headers=provider)
    assert page.status_code == 200, page.text
    [card] = page.json()["requests"]
    assert (card["id"], card["purpose"], card["level_rows"]) == (request_id, "questions", None)
    assert card["fixes"] == [
        {
            "kind": "diagnosis",
            "text": card["questions"][0]["text"],
            "element": None,
            "section": "questions",
            "detail": None,
            "listing": None,
        }
    ]

    body = {
        "items": [{"request_id": request_id, "answers": ANSWERS}],
        "confirmed": True,
        "attestation": ADDENDUM_ATTESTATION,
        "signature_id": await account_signature(harness, provider),
    }
    signed = await harness.client.post("/api/my-notes/sign", headers=provider, json=body)

    assert signed.status_code == 200, signed.text
    assert [item["request_id"] for item in signed.json()["signed"]] == [request_id]
    async with SessionFactory() as db:
        attestation = await db.scalar(select(ProviderAttestation))
    assert (attestation.answer, attestation.via) == ("signed", "account")
    home = await my_notes(harness, provider)
    assert home["needs_you"] == []
    assert [(row["request_id"], row["note_id"]) for row in home["waiting"]] == [(request_id, note_id)]
    entries = [entry for entry in await access_log(harness, practice.admin) if entry["actor_kind"] == "provider"]
    assert "signed addendum" in [entry["action"] for entry in entries]
    assert all("signed in to Bodha Assure" in (entry["detail"] or "") for entry in entries)


async def test_a_provider_answers_a_level_request_from_their_account_without_money_or_risk(harness, icd_catalog):
    practice, note_id, provider = await _level_request(harness, icd_catalog)
    home = await my_notes(harness, provider)
    assert [(row["note_id"], row["purpose"]) for row in home["needs_you"]] == [(note_id, "level_change")]
    page = await harness.client.get(f"/api/my-notes/notes/{note_id}", headers=provider)
    [card] = page.json()["requests"]
    rows = card["level_rows"]
    assert [row["element"] for row in rows] == ["problems", "data", "risk", "time"]
    assert {row["needed"] for row in rows[:3]} == {"High"}
    assert card["fixes"] == [
        {"kind": "visit_level", "text": None, "element": element, "section": "missing", "detail": None, "listing": None}
        for element in ("problems", "data", "risk")
    ]
    assert card["level_change"]["answers"] == ["accept", "addendum"]
    assert card["level_change"]["steps"] == ["99213", "99214", "99215"]
    shown = json.dumps(page.json())
    assert not any(word.lower() in shown.lower() for word in MONEY_AND_RISK)

    body = {
        "request_id": card["id"],
        "answer": "accept",
        "confirmed": True,
        "attestation": LEVEL_ATTESTATION,
        "signature_id": await account_signature(harness, provider),
    }
    answered = await harness.client.post("/api/my-notes/level-change", headers=provider, json=body)

    assert (answered.status_code, answered.json()) == (200, {"status": "answered", "answer": "accept"})
    async with SessionFactory() as db:
        attestation = await db.scalar(select(ProviderAttestation))
    assert (attestation.answer, attestation.via, attestation.purpose) == ("accept", "account", "level_change")
    assert (await my_notes(harness, provider))["needs_you"] == []


async def test_a_provider_with_an_account_gets_a_nudge_without_a_link_token(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    before = len(harness.messenger.sent)

    await ask_questions(harness, practice, note_id)

    [(to, body)] = [item for item in harness.messenger.sent[before:] if item[0] == VARGA]
    assert harness.messenger.subjects[-1] == "1 visit note needs you at Lakeside"
    lines = body.splitlines()
    assert lines[0] == "Hello Elena Varga,"
    assert lines[1].startswith("1 visit note needs you at Lakeside. Answer by ")
    assert lines[2:4] == [
        "Visit 1 · 1 thing missing: Diagnosis detail",
        f"Sign in to Bodha Assure: https://app.test/my-notes?practice={practice.id}",
    ]
    assert "#" not in body and "/respond" not in body
    assert re.search(r"\b\d{6}\b", body) is None
    assert not any(word in body for word in PATIENT_WORDS)
    async with SessionFactory() as db:
        [message] = (await db.scalars(select(ProviderMessage))).all()
    assert (message.via, message.token_hash) == ("account", None)
    inbox = (await harness.client.get("/api/inbox", headers=provider)).json()
    [item] = inbox["items"]
    assert (item["kind"], item["payload"], item["patient_name"], item["note_id"]) == (
        "provider_requests",
        {"notes": 1},
        None,
        None,
    )


async def test_a_provider_without_an_account_keeps_the_link_email(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    await ask_questions(harness, practice, note_id)

    assert harness.messenger.sent[-1][0] == VARGA
    assert "/respond#" in harness.messenger.sent[-1][1]
    async with SessionFactory() as db:
        [message] = (await db.scalars(select(ProviderMessage))).all()
    assert message.via == "link" and message.token_hash is not None


async def test_an_answered_level_stays_on_the_note_page_and_cannot_be_answered_twice(harness, icd_catalog):
    practice, note_id, provider = await _level_request(harness, icd_catalog)
    page = await harness.client.get(f"/api/my-notes/notes/{note_id}", headers=provider)
    [card] = page.json()["requests"]
    body = {
        "request_id": card["id"],
        "answer": "accept",
        "confirmed": True,
        "attestation": LEVEL_ATTESTATION,
        "signature_id": await account_signature(harness, provider),
    }
    first = await harness.client.post("/api/my-notes/level-change", headers=provider, json=body)
    again = await harness.client.post("/api/my-notes/level-change", headers=provider, json=body)
    reloaded = await harness.client.get(f"/api/my-notes/notes/{note_id}", headers=provider)

    assert (first.status_code, again.status_code) == (200, 409)
    assert [(item["id"], item["status"]) for item in reloaded.json()["requests"]] == [(card["id"], "answered")]
    assert reloaded.json()["requests"][0]["fixes"] == []
