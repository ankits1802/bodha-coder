from app.services.addenda import NO_QUESTION
from app.services.service_tiers import QUERIES_REFUSED
from app.services.written_questions import NO_CODES, NO_MONEY
from tests.api.review_helpers import note_detail, provider_signature
from tests.builders import reviewed_note, sign_in

WRITTEN = "Please document the stage of the chronic kidney disease."
ANSWER = "Stage 3a, eGFR 52"


async def _ask(harness, practice, note_id: str, **chosen):
    body = {"questions": [], "written": [], "channel": "email", **chosen}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)


async def _provider(harness) -> dict[str, str]:
    link = harness.messenger.last_fragment()
    await harness.client.post("/api/respond/code", json={"token": link})
    verified = await harness.client.post(
        "/api/respond/verify", json={"token": link, "code": harness.messenger.last_code()}
    )
    assert verified.status_code == 200, verified.text
    return {"Authorization": f"Bearer {verified.json()['provider_token']}"}


async def test_a_written_question_goes_alone_and_is_answered_in_the_providers_own_words(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    asked = await _ask(harness, practice, note_id, written=[f"  {WRITTEN}  "])

    assert asked.status_code == 200, asked.text
    provider = await _provider(harness)
    [question] = (await harness.client.get("/api/respond", headers=provider)).json()["questions"]
    assert (question["text"], question["context"], question["options"]) == (WRITTEN, [], ["Other"])
    assert question["key"].startswith("written:")
    body = {
        "answers": [{"key": question["key"], "choice": "Other", "comment": ANSWER}],
        "confirmed": True,
        "signature_id": await provider_signature(harness, provider),
    }
    signed = await harness.client.post("/api/respond", headers=provider, json=body)
    assert signed.json()["status"] == "answered", signed.text
    texts = (await note_detail(harness, practice, note_id))["texts"]
    assert any(f"{WRITTEN} {ANSWER}." in text["text"] for text in texts)


async def test_written_questions_join_the_chosen_ones_in_one_request(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    chosen = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}

    asked = await _ask(harness, practice, note_id, questions=[chosen], written=[WRITTEN])

    assert asked.status_code == 200, asked.text
    [request] = (await note_detail(harness, practice, note_id))["requests"]
    assert [item["text"] for item in request["questions"]] == ["What stage is the kidney disease?", WRITTEN]


async def test_a_written_question_never_mentions_payment_or_a_visit_code_and_is_never_empty(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    refusals = [
        (await _ask(harness, practice, note_id, written=["Would documenting this raise the payment?"])),
        (await _ask(harness, practice, note_id, written=["Does the note support 99215?"])),
        (await _ask(harness, practice, note_id)),
        (await _ask(harness, practice, note_id, written=[WRITTEN, WRITTEN.upper()])),
    ]

    assert [(item.status_code, item.json()["message"]) for item in refusals[:3]] == [
        (422, NO_MONEY),
        (422, NO_CODES),
        (422, NO_QUESTION),
    ]
    assert refusals[3].status_code == 422
    assert (await note_detail(harness, practice, note_id))["requests"] == []


async def test_the_same_written_question_is_not_sent_twice(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await _ask(harness, practice, note_id, written=[WRITTEN])).status_code == 200

    again = await _ask(harness, practice, note_id, written=[f"{WRITTEN.lower()} "])

    assert again.status_code == 409


async def test_a_practice_whose_tier_leaves_out_provider_questions_cannot_ask(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    lowered = await harness.client.put(
        f"/api/hq/practices/{practice.id}/service-tier", headers=hq, json={"tier": "coding", "rate_cents": None}
    )
    assert lowered.status_code == 204, lowered.text

    refused = await _ask(harness, practice, note_id, written=[WRITTEN])

    assert (refused.status_code, refused.json()["message"]) == (403, QUERIES_REFUSED)
    assert (await note_detail(harness, practice, note_id))["requests"] == []
