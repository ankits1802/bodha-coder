import re

from app.core.db import SessionFactory
from app.models import utcnow
from app.services.provider_messages import send_due_messages
from tests.api.provider_account_helpers import provider_account
from tests.api.review_helpers import provider_requests, provider_session, read_note_for, send_morning_messages
from tests.builders import practice_with_provider, reviewed_note

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
WRITTEN = "Please document the decision you made about each blood pressure medication at this visit."
MISSING_ON_25_NOVEMBER = "Visit 1 · 2 things missing: Medical necessity · Diagnosis detail"
NOTE_WORDS = (
    "Reyes",
    "Marisol",
    "female",
    "2026-11-25",
    "25 Nov 2026",
    "25 Nov",
    "99215",
    "99214",
    "I10",
    "E11",
    "I12",
    "N18",
    "R20",
    "diabetes",
    "hypertens",
    "CKD",
    "kidney",
    "tingling",
    "blood pressure",
    "medication",
    "stage",
    "decision",
    "What stage",
    "Please document",
)
MARISOL = "2026-11-25 - REYES MARISOL - 99215 - Progress.pdf"
JONAH = "2026-11-25 - PIKE JONAH - 99215 - Progress.pdf"
VARGA = "varga@clinic.example.com"
LINK = re.compile(r"https?://\S+")
PATIENT_WORDS = ("Reyes", "Marisol", "Pike", "Jonah", "2026-11-25", "kidney", "CKD", "99215")


async def _ask(harness, practice, note_id, *, hold: bool) -> str:
    body = {"questions": [QUESTION], "channel": "email", "hold": hold}
    response = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert response.status_code == 200, response.text
    return response.json()["request_id"]


def _to_provider(harness) -> list[tuple[str, str]]:
    return [(to, body) for to, body in harness.messenger.sent if to == VARGA]


async def _send_due_now(harness) -> int:
    async with SessionFactory() as db:
        return await send_due_messages(db, harness.messenger, utcnow())


async def _two_notes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    first = await read_note_for(harness, icd_catalog, practice, MARISOL)
    second = await read_note_for(harness, icd_catalog, practice, JONAH)
    return practice, first, second


async def test_requests_that_do_not_hold_the_claim_wait_for_one_morning_email(harness, icd_catalog):
    practice, first, second = await _two_notes(harness, icd_catalog)
    await _ask(harness, practice, first, hold=False)
    await _ask(harness, practice, second, hold=False)
    assert _to_provider(harness) == []

    assert await send_morning_messages(harness) == 1
    assert await _send_due_now(harness) == 0

    [(_, body)] = _to_provider(harness)
    assert harness.messenger.subjects[-1] == "2 visit notes need your answers - Lakeside"
    lines = body.splitlines()
    assert lines[0] == "Hello Elena Varga,"
    assert lines[1] == (
        "Practice Admin (Admin) at Lakeside asked about 2 of your visit notes: 2 questions, about 4 minutes."
    )
    assert lines[2] == "Visits 1–2 · 2 things missing: Diagnosis detail (2)"
    assert lines[3].startswith("Please answer by ")
    assert "Your answers become a signed addendum on each note, in your own words." in lines
    assert any(line.startswith("Open your requests: ") and "/respond#" in line for line in lines)
    assert lines[lines.index("--") + 1].startswith("You receive this because Lakeside lists you as a provider")
    assert not any(word in body for word in PATIENT_WORDS)
    sender = harness.messenger.senders[-1]
    assert (sender.on_behalf_of, sender.reply_to) == ("Lakeside", "admin@lakeside.example.com")
    provider = await provider_session(harness, harness.messenger.last_fragment())
    assert len(await provider_requests(harness, provider)) == 2


async def test_a_request_that_holds_the_claim_goes_at_once_and_carries_the_waiting_ones(harness, icd_catalog):
    practice, first, second = await _two_notes(harness, icd_catalog)
    await _ask(harness, practice, first, hold=False)
    await _ask(harness, practice, second, hold=True)

    [(_, body)] = _to_provider(harness)
    assert harness.messenger.subjects[-1] == "2 visit notes need your answers - Lakeside"
    assert await _send_due_now(harness) == 0
    assert len(_to_provider(harness)) == 1
    assert "Open your requests: " in body


async def test_a_withdrawn_request_is_mentioned_once_in_the_next_email(harness, icd_catalog):
    practice, first, second = await _two_notes(harness, icd_catalog)
    await _ask(harness, practice, first, hold=True)
    cancelled = await harness.client.post(f"/api/notes/{first}/cancel-request", headers=practice.admin)
    assert cancelled.status_code == 200, cancelled.text
    assert len(_to_provider(harness)) == 1

    await _ask(harness, practice, second, hold=True)

    *_, (_, told) = _to_provider(harness)
    assert "1 request was withdrawn by the practice." in told.splitlines()
    assert harness.messenger.subjects[-1] == "1 visit note needs your answers - Lakeside"
    detail = (await harness.client.get(f"/api/notes/{first}", headers=practice.admin)).json()
    assert detail["requests"][0]["status"] == "cancelled" and detail["requests"][0]["cancelled_at"] is not None


async def _ask_with_a_written_question(harness, practice, note_id: str) -> None:
    body = {"questions": [QUESTION], "written": [WRITTEN], "channel": "email"}
    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert asked.status_code == 200, asked.text


def _free_of_the_note(body: str) -> bool:
    words = LINK.sub("", body).lower()
    return not any(word.lower() in words for word in NOTE_WORDS)


async def test_the_link_email_says_what_the_visit_misses_by_kind_and_nothing_of_the_note(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    await _ask_with_a_written_question(harness, practice, note_id)

    [(_, body)] = _to_provider(harness)
    lines = body.splitlines()
    assert lines[2] == MISSING_ON_25_NOVEMBER
    assert lines[3].startswith("Please answer by ")
    assert lines[5].startswith("Open your requests: ") and "/respond#" in lines[5]
    assert _free_of_the_note(body)


async def test_the_nudge_says_what_the_visit_misses_by_kind_and_nothing_of_the_note(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await provider_account(harness, practice)
    before = len(harness.messenger.sent)

    await _ask_with_a_written_question(harness, practice, note_id)

    [(_, body)] = [item for item in harness.messenger.sent[before:] if item[0] == VARGA]
    lines = body.splitlines()
    assert lines[1].startswith("1 visit note needs you at Lakeside. Answer by ")
    assert lines[2] == MISSING_ON_25_NOVEMBER
    assert lines[3] == f"Sign in to Bodha Assure: https://app.test/my-notes?practice={practice.id}"
    assert _free_of_the_note(body)
