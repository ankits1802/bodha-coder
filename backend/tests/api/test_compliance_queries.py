from datetime import timedelta

from sqlalchemy import update

from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.models import AddendumRequest, ProviderMessage, utcnow
from app.services.compliance_queries import (
    ASKED_BY_COMPLIANCE,
    FLAGGER_REFUSED,
    NOT_YOUR_REQUEST,
    WAITING_FOR_COMPLIANCE,
)
from app.services.reminders import expire_requests
from tests.api.return_helpers import CODER, FLAG, compliance_member, flag, matching_report_with_critical_risk
from tests.api.review_helpers import note_detail, provider_requests, provider_session, sign_answers
from tests.builders import invite_member, maintenance, read_next_note, reviewed_note, sign_in
from tests.fakes import NOTE_TEXT, text_pdf

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}


async def _ask(harness, headers: dict[str, str], note_id: str):
    body = {"questions": [QUESTION], "channel": "email"}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=headers, json=body)


async def test_compliance_asks_for_an_addendum_and_the_note_waits_on_the_provider_with_the_flag_cleared(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await flag(harness, practice.admin, note_id)
    compliance = await compliance_member(harness, practice)

    asked = await _ask(harness, compliance, note_id)

    assert asked.status_code == 200, asked.text
    detail = await note_detail(harness, practice, note_id)
    note = detail["note"]
    assert (note["lane"], note["lane_reason"], note["flag_reason"]) == ("provider", "waiting_on_provider", None)
    assert [request["status"] for request in detail["requests"]] == ["sent"]
    last = detail["history"]["changes"][-1]
    assert (last["field"], last["old"], last["new"], last["reason"], last["by"]) == (
        "flag",
        FLAG,
        None,
        ASKED_BY_COMPLIANCE,
        "Jordan Diaz",
    )


def _risky_with_a_question() -> ReviewReport:
    report = matching_report_with_critical_risk()
    unclear = {"status": "needs_specificity", "suggestion": "Stage not documented"}
    diagnoses = [item.model_copy(update=unclear) if item.icd10 == "N18.30" else item for item in report.diagnoses or []]
    return report.model_copy(update={"diagnoses": diagnoses})


async def test_an_audit_risk_note_goes_to_the_provider_once_compliance_asks(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _risky_with_a_question())
    before = await note_detail(harness, practice, note_id)
    assert (before["note"]["lane"], before["note"]["lane_reason"]) == ("compliance", "audit_risk")
    compliance = await compliance_member(harness, practice)

    asked = await _ask(harness, compliance, note_id)

    assert asked.status_code == 200, asked.text
    after = await note_detail(harness, practice, note_id)
    assert (after["note"]["lane"], after["note"]["lane_reason"]) == ("provider", "waiting_on_provider")
    assert after["history"]["changes"] == []


async def test_a_note_waiting_for_compliance_is_asked_about_only_by_compliance_and_never_by_its_flagger(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, **CODER)
    coder = await sign_in(harness.client, CODER["email"], secret_box=practice.secrets)
    await flag(harness, practice.admin, note_id)

    by_coder = await _ask(harness, coder, note_id)
    by_flagger = await _ask(harness, practice.admin, note_id)

    assert (by_coder.status_code, by_coder.json()["message"]) == (409, WAITING_FOR_COMPLIANCE)
    assert (by_flagger.status_code, by_flagger.json()["message"]) == (403, FLAGGER_REFUSED)
    detail = await note_detail(harness, practice, note_id)
    assert (detail["note"]["lane"], detail["requests"]) == ("compliance", [])


async def test_compliance_does_not_ask_about_notes_outside_its_lane(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    compliance = await compliance_member(harness, practice)

    refused = await _ask(harness, compliance, note_id)

    assert refused.status_code == 403
    assert (await note_detail(harness, practice, note_id))["requests"] == []


async def _a_day_later() -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(ProviderMessage).values(created_at=ProviderMessage.created_at - timedelta(hours=25)))
        await db.commit()


async def test_compliance_reminds_and_cancels_the_requests_it_sent_and_no_others(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await flag(harness, practice.admin, note_id)
    compliance = await compliance_member(harness, practice)
    assert (await _ask(harness, compliance, note_id)).status_code == 200
    await _a_day_later()

    reminded = await harness.client.post(f"/api/notes/{note_id}/remind", headers=compliance)
    cancelled = await harness.client.post(f"/api/notes/{note_id}/cancel-request", headers=compliance)

    assert (reminded.status_code, cancelled.status_code) == (200, 200), (reminded.text, cancelled.text)
    after = await note_detail(harness, practice, note_id)
    assert [request["status"] for request in after["requests"]] == ["cancelled"]
    assert (after["note"]["lane"], after["note"]["flag_reason"]) == ("compliance", FLAG)


async def test_a_note_compliance_asked_about_returns_to_compliance_when_the_provider_never_answers(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _risky_with_a_question())
    compliance = await compliance_member(harness, practice)
    assert (await _ask(harness, compliance, note_id)).status_code == 200
    async with SessionFactory() as db:
        await db.execute(update(AddendumRequest).values(expires_at=utcnow() - timedelta(minutes=1)))
        await db.commit()
        assert await expire_requests(db, harness.messenger) == 1

    after = (await note_detail(harness, practice, note_id))["note"]
    assert (after["lane"], after["lane_reason"]) == ("compliance", "audit_risk")


async def _answer(harness) -> None:
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    signed = await sign_answers(harness, provider, request["id"], [{"key": QUESTION["key"], "choice": "Yes"}])
    assert signed.status_code == 200, signed.text


async def test_the_signed_answer_keeps_the_clearance_and_a_replaced_document_ends_it(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _risky_with_a_question())
    compliance = await compliance_member(harness, practice)
    assert (await _ask(harness, compliance, note_id)).status_code == 200
    await _answer(harness)
    await read_next_note(harness, icd_catalog, matching_report_with_critical_risk())
    answered = (await note_detail(harness, practice, note_id))["note"]

    amended = {"file": ("amended.pdf", text_pdf("Amended after review. " + NOTE_TEXT), "application/pdf")}
    replaced = await harness.client.post(f"/api/notes/{note_id}/document", headers=practice.admin, files=amended)
    assert replaced.status_code == 200, replaced.text
    await read_next_note(harness, icd_catalog, matching_report_with_critical_risk())
    after = (await note_detail(harness, practice, note_id))["note"]

    assert answered["lane"] != "compliance"
    assert (after["lane"], after["lane_reason"]) == ("compliance", "audit_risk")


async def test_compliance_cannot_remind_or_cancel_a_request_someone_else_sent(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await _ask(harness, practice.admin, note_id)).status_code == 200
    compliance = await compliance_member(harness, practice)
    await _a_day_later()

    reminded = await harness.client.post(f"/api/notes/{note_id}/remind", headers=compliance)
    cancelled = await harness.client.post(f"/api/notes/{note_id}/cancel-request", headers=compliance)

    assert (reminded.status_code, reminded.json()["message"]) == (403, NOT_YOUR_REQUEST)
    assert (cancelled.status_code, cancelled.json()["message"]) == (403, NOT_YOUR_REQUEST)
    assert [request["status"] for request in (await note_detail(harness, practice, note_id))["requests"]] == ["sent"]
