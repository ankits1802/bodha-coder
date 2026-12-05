import asyncio

from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import AddendumDraft
from app.services.reminders import expire_requests
from tests.api.review_helpers import provider_requests, provider_signature, sign_answers
from tests.builders import reviewed_note

QUESTION = "What stage is the kidney disease?"
ADDENDUM_END = "for the visit of 25 Nov 2026:\nCKD, stable: Yes."


async def _ask(harness, practice, note_id):
    response = await harness.client.post(
        f"/api/notes/{note_id}/ask",
        headers=practice.admin,
        json={
            "questions": [{"key": "dx:N18.30", "text": QUESTION}],
            "channel": "email",
            "hold": True,
        },
    )
    assert response.status_code == 200, response.text
    return harness.messenger.last_fragment()


async def _provider_session(harness, token: str) -> dict[str, str]:
    sent = await harness.client.post("/api/respond/code", json={"token": token})
    assert sent.status_code == 200 and "@" not in sent.json()["sent_to"][2:-2]
    verified = await harness.client.post(
        "/api/respond/verify", json={"token": token, "code": harness.messenger.last_code()}
    )
    return {"Authorization": f"Bearer {verified.json()['provider_token']}"}


async def test_the_provider_answers_and_the_note_is_read_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    token = await _ask(harness, practice, note_id)
    assert harness.messenger.sent[-1][0] == "varga@clinic.example.com"
    assert (await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)).status_code == 409

    provider = await _provider_session(harness, token)
    [request] = await provider_requests(harness, provider)
    assert request["questions"][0]["options"] == ["Yes", "No", "Clinically undetermined", "Other"]
    assert request["questions"][0]["topic"] == "CKD, stable"
    assert request["texts"][0]["source"] == "document"
    assert (request["place_name"], request["requested_by"]) == ("Office", "Practice Admin")

    answered = await sign_answers(harness, provider, request["id"], [{"key": "dx:N18.30", "choice": "Yes"}])
    [signed] = answered.json()["signed"]
    assert signed["addendum_text"].startswith("Late entry by Elena Varga, MD on ")
    assert signed["addendum_text"].endswith(ADDENDUM_END)

    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert [text["source"] for text in detail["texts"]] == ["document", "addendum"]
    assert [(a["revision"], a["reason"], a["status"]) for a in detail["history"]["analyses"]][-1] == (
        2,
        "addendum",
        "queued",
    )
    assert detail["note"]["status"] == "queued"
    assert detail["requests"][0]["status"] == "answered"


async def test_a_wrong_code_is_refused_and_attempts_are_limited(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    token = await _ask(harness, practice, note_id)
    await harness.client.post("/api/respond/code", json={"token": token})
    for _ in range(5):
        wrong = await harness.client.post("/api/respond/verify", json={"token": token, "code": "000000"})
        assert wrong.status_code == 401
    right = await harness.client.post(
        "/api/respond/verify", json={"token": token, "code": harness.messenger.last_code()}
    )
    assert right.status_code == 401


async def test_a_provider_token_opens_nothing_else(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await _provider_session(harness, await _ask(harness, practice, note_id))
    assert (await harness.client.get("/api/today", headers=provider)).status_code == 401


async def test_other_needs_the_provider_s_own_words(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await _provider_session(harness, await _ask(harness, practice, note_id))
    [request] = await provider_requests(harness, provider)
    response = await sign_answers(harness, provider, request["id"], [{"key": "dx:N18.30", "choice": "Other"}])
    assert response.status_code == 422


async def test_a_question_about_a_short_visit_element_reaches_the_provider_without_a_code(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    asked_keys = [item["key"] for item in detail["findings"] if item["kind"] == "cdi_query"]
    assert sorted(asked_keys) == ["level:data", "level:problems", "level:risk"]
    body = {"questions": [{"key": "level:risk", "text": ""}], "channel": "email", "hold": True}
    sent = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert sent.status_code == 200, sent.text

    provider = await _provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    [question] = request["questions"]
    assert question["key"] == "level:risk"
    assert question["context"] == ["increase metformin", "A1c 8.4"]
    assert question["options"][-2:] == ["Clinically undetermined", "Other"] and len(question["options"]) == 5
    assert not any(word in question["text"] for word in ("99214", "99215", "level", "$", "pay"))


async def test_the_provider_may_reword_the_addendum_and_the_edit_is_recorded_as_theirs(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await _provider_session(harness, await _ask(harness, practice, note_id))
    [request] = await provider_requests(harness, provider)
    own_words = "Chronic kidney disease stage 3a, stable on current treatment."

    signed = await sign_answers(
        harness, provider, request["id"], [{"key": "dx:N18.30", "choice": "Yes"}], wording=own_words
    )

    assert signed.status_code == 200, signed.text
    assert signed.json()["signed"][0]["addendum_text"].endswith(f"for the visit of 25 Nov 2026:\n{own_words}")
    texts = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["texts"]
    assert texts[-1]["text"].endswith(own_words)
    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    edits = [(e["actor_kind"], e["note_id"]) for e in log if e["action"] == "edited addendum wording"]
    assert edits == [("provider", note_id)]


async def _signed_once(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await _provider_session(harness, await _ask(harness, practice, note_id))
    [request] = await provider_requests(harness, provider)
    return practice, note_id, provider, request["id"]


async def _addenda(harness, practice, note_id) -> int:
    texts = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["texts"]
    return sum(1 for text in texts if text["source"] == "addendum")


async def test_signing_again_returns_the_signed_addendum_without_a_second_record_or_email(harness, icd_catalog):
    practice, note_id, provider, request_id = await _signed_once(harness, icd_catalog)
    answers = [{"key": "dx:N18.30", "choice": "Yes"}]
    first = await sign_answers(harness, provider, request_id, answers)
    told = len(harness.messenger.sent)

    second = await sign_answers(harness, provider, request_id, answers)

    assert (first.status_code, second.status_code) == (200, 200), second.text
    assert second.json()["signed"] == first.json()["signed"]
    assert len(harness.messenger.sent) == told
    assert await _addenda(harness, practice, note_id) == 1


async def test_two_signs_sent_at_once_make_one_addendum(harness, icd_catalog):
    practice, note_id, provider, request_id = await _signed_once(harness, icd_catalog)
    body = {
        "items": [{"request_id": request_id, "answers": [{"key": "dx:N18.30", "choice": "Yes"}], "wording": None}],
        "confirmed": True,
        "signature_id": await provider_signature(harness, provider),
    }

    replies = await asyncio.gather(*(harness.client.post("/api/respond", headers=provider, json=body) for _ in "ab"))

    assert [reply.status_code for reply in replies] == [200, 200], [reply.text for reply in replies]
    assert replies[0].json()["signed"] == replies[1].json()["signed"]
    assert await _addenda(harness, practice, note_id) == 1


async def _drafts() -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count()).select_from(AddendumDraft)) or 0


async def _expiry_pass(harness) -> None:
    async with SessionFactory() as db:
        await expire_requests(db, harness.messenger)


async def test_a_draft_is_kept_while_its_request_is_open_and_deleted_once_it_closes(harness, icd_catalog):
    practice, note_id, provider, request_id = await _signed_once(harness, icd_catalog)
    draft = {"answers": [{"key": "dx:N18.30", "choice": "Yes"}], "wording": None}
    saved = await harness.client.put(f"/api/respond/requests/{request_id}/draft", headers=provider, json=draft)
    assert saved.status_code == 200, saved.text

    await _expiry_pass(harness)
    assert await _drafts() == 1

    cancelled = await harness.client.post(
        f"/api/notes/{note_id}/cancel-request", headers=practice.admin, json={"request_id": request_id}
    )
    assert cancelled.status_code == 200, cancelled.text
    await _expiry_pass(harness)
    assert await _drafts() == 0
