from tests.api.review_helpers import note_detail, provider_requests, provider_session, sign_answers
from tests.builders import reviewed_note

STAGE = "Please document the stage of the chronic kidney disease."
STATIN = "Please document the reason the statin was stopped."
NOT_APPLICABLE = "Doesn't apply"


async def _asked(harness, practice, note_id: str, *, written: list[str], questions: list[dict] | None = None):
    body = {"questions": questions or [], "written": written, "channel": "email"}
    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert asked.status_code == 200, asked.text
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    return provider, request


async def test_a_written_question_answered_doesnt_apply_keeps_its_reason_and_adds_no_line(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider, request = await _asked(harness, practice, note_id, written=[STAGE, STATIN])
    stage, statin = request["questions"]
    answers = [
        {"key": stage["key"], "choice": "Other", "comment": "Stage 3a"},
        {"key": statin["key"], "choice": NOT_APPLICABLE, "comment": "The statin was not stopped"},
    ]

    draft = await harness.client.put(
        f"/api/respond/requests/{request['id']}/draft", headers=provider, json={"answers": answers, "wording": None}
    )
    signed = await sign_answers(harness, provider, request["id"], answers)

    assert draft.status_code == 200, draft.text
    assert draft.json()["preview"].splitlines()[1:] == ["The stage of the chronic kidney disease: Stage 3a."]
    assert signed.status_code == 200, signed.text
    detail = await note_detail(harness, practice, note_id)
    assert detail["texts"][-1]["text"].splitlines()[1:] == ["The stage of the chronic kidney disease: Stage 3a."]
    [answered] = detail["requests"]
    assert answered["answers"][1] == {
        "key": statin["key"],
        "choice": NOT_APPLICABLE,
        "comment": "The statin was not stopped",
    }


async def test_when_every_answer_is_doesnt_apply_the_request_closes_without_an_addendum(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    before = await note_detail(harness, practice, note_id)
    provider, request = await _asked(harness, practice, note_id, written=[STAGE])
    [question] = request["questions"]

    signed = await sign_answers(harness, provider, request["id"], [{"key": question["key"], "choice": NOT_APPLICABLE}])

    assert signed.status_code == 200, signed.text
    assert signed.json()["signed"] == [{"request_id": request["id"], "addendum_text": ""}]
    detail = await note_detail(harness, practice, note_id)
    assert len(detail["texts"]) == len(before["texts"])
    assert detail["note"]["status"] == "ready"
    assert [(item["status"], item["addendum_text"]) for item in detail["requests"]] == [("answered", None)]


async def test_doesnt_apply_is_offered_for_written_questions_only(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider, request = await _asked(
        harness, practice, note_id, written=[STAGE], questions=[{"key": "dx:N18.30", "text": ""}]
    )
    chosen, written = request["questions"]

    refused = await sign_answers(
        harness,
        provider,
        request["id"],
        [{"key": chosen["key"], "choice": NOT_APPLICABLE}, {"key": written["key"], "choice": NOT_APPLICABLE}],
    )

    assert NOT_APPLICABLE not in chosen["options"] and NOT_APPLICABLE in written["options"]
    assert (refused.status_code, refused.json()["message"]) == (422, "answer every question with one of its choices")
