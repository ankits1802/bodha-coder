from app.services.addenda import NO_QUESTION
from app.services.service_tiers import QUERIES_REFUSED
from app.services.written_questions import (
    LABEL_WORDS,
    NO_CODES,
    NO_LABELS,
    NO_MONEY,
    NOT_IN_NOTE,
    leading_reason,
)
from tests.api.review_helpers import note_detail, provider_requests, sign_answers
from tests.builders import kept_on_coding, reviewed_note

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
    [request] = await provider_requests(harness, provider)
    [question] = request["questions"]
    assert (question["text"], question["context"], question["options"]) == (WRITTEN, [], ["Other", "Doesn't apply"])
    assert question["topic"] == "The stage of the chronic kidney disease"
    assert question["key"].startswith("written:")
    answers = [{"key": question["key"], "choice": "Other", "comment": ANSWER}]
    signed = await sign_answers(harness, provider, request["id"], answers)
    assert signed.status_code == 200, signed.text
    texts = (await note_detail(harness, practice, note_id))["texts"]
    assert texts[-1]["text"].splitlines()[-1] == f"The stage of the chronic kidney disease: {ANSWER}."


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


async def test_no_code_of_any_kind_reaches_the_provider_in_written_or_edited_wording(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    edited = {"key": "dx:N18.30", "text": "Does the documentation support N18.31?"}

    refusals = [
        await _ask(harness, practice, note_id, written=["Was G2212 time documented?"]),
        await _ask(harness, practice, note_id, written=["Is E11.65 the right diagnosis?"]),
        await _ask(harness, practice, note_id, written=["Should 1123F be reported?"]),
        await _ask(harness, practice, note_id, questions=[edited]),
        await _ask(harness, practice, note_id, questions=[{"key": "dx:N18.30", "text": "Will this be paid?"}]),
    ]

    assert [(item.status_code, item.json()["message"]) for item in refusals] == [
        (422, NO_CODES),
        (422, NO_CODES),
        (422, NO_CODES),
        (422, NO_CODES),
        (422, NO_MONEY),
    ]
    assert (await note_detail(harness, practice, note_id))["requests"] == []


async def test_a_written_question_carries_a_quote_only_from_the_note(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    quoted = {"text": WRITTEN, "quote": "eGFR   38."}

    invented = await _ask(harness, practice, note_id, written=[{"text": WRITTEN, "quote": "eGFR 52"}])
    asked = await _ask(harness, practice, note_id, written=[quoted])

    assert (invented.status_code, invented.json()["message"]) == (422, NOT_IN_NOTE)
    assert asked.status_code == 200, asked.text
    [request] = (await note_detail(harness, practice, note_id))["requests"]
    assert request["questions"][0]["context"] == ["eGFR 38."]


async def test_the_same_written_question_is_not_sent_twice(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await _ask(harness, practice, note_id, written=[WRITTEN])).status_code == 200

    again = await _ask(harness, practice, note_id, written=[f"{WRITTEN.lower()} "])

    assert again.status_code == 409


async def test_a_practice_whose_tier_leaves_out_provider_questions_cannot_ask(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await kept_on_coding(practice.id)

    refused = await _ask(harness, practice, note_id, written=[WRITTEN])

    assert (refused.status_code, refused.json()["message"]) == (403, QUERIES_REFUSED)
    assert (await note_detail(harness, practice, note_id))["requests"] == []


async def test_no_billing_coding_or_level_word_is_sent_in_written_or_edited_wording(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    edited = {"key": "dx:N18.30", "text": "Could the coders confirm the kidney disease stage?"}

    refusals = [
        await _ask(harness, practice, note_id, written=["Please document more so we can rebill this visit."]),
        await _ask(harness, practice, note_id, written=["Please document the complexity of your decisions."]),
        await _ask(harness, practice, note_id, written=["Was this a level 4 or a level IV visit?"]),
        await _ask(harness, practice, note_id, written=["Please document the E&M work to avoid a denial."]),
        await _ask(harness, practice, note_id, written=["Would CMS or the insurer see an overpayment here?"]),
        await _ask(harness, practice, note_id, written=["Should a modifier go on this visit?"]),
        await _ask(harness, practice, note_id, questions=[edited]),
    ]

    assert {(item.status_code, item.json()["message"]) for item in refusals} == {(422, NO_LABELS)}
    assert (await note_detail(harness, practice, note_id))["requests"] == []


async def test_every_question_the_provider_reads_holds_no_code_money_or_billing_word(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    chosen = [
        {"key": "dx:N18.30", "text": "What stage is the kidney disease?"},
        {"key": "level:risk", "text": ""},
        {"key": "level:problems", "text": ""},
    ]

    asked = await _ask(harness, practice, note_id, questions=chosen, written=[WRITTEN])

    assert asked.status_code == 200, asked.text
    [request] = await provider_requests(harness, await _provider(harness))
    assert len(request["questions"]) == 4
    for question in request["questions"]:
        for text in (question["text"], question.get("topic") or "", *question["options"]):
            assert leading_reason(text) is None, text
            assert LABEL_WORDS.search(text) is None, text
