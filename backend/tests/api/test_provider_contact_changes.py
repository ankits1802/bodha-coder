from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ProviderMessage
from tests.api.review_helpers import access_rows, bearer, send_next_morning_reminders
from tests.builders import invite_member, reviewed_note, sign_in

PROVIDER_EMAIL = "varga@clinic.example.com"
MASKED_EMAIL = "va" + "•" * 20 + "om"
CORRECTED = "e.varga@lakeside.example.com"
QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
NOTICE = (
    "Lakeside no longer uses this address for provider requests in Bodha Assure. "
    "If you did not expect this, contact Lakeside."
)


async def _save(harness, practice, **changes) -> None:
    body = {"name": "Elena Varga", "credential": "MD", "npi": "1234567893", "place_code": "11", "email": PROVIDER_EMAIL}
    path = f"/api/providers/{practice.provider_id}"
    saved = await harness.client.put(path, headers=practice.admin, json={**body, **changes})
    assert saved.status_code == 204, saved.text


async def _link(harness, practice, note_id) -> str:
    body = {"questions": [QUESTION], "channel": "email"}
    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert asked.status_code == 200, asked.text
    return harness.messenger.last_fragment()


async def _verified(harness, link: str) -> dict[str, str]:
    await harness.client.post("/api/respond/code", json={"token": link})
    body = {"token": link, "code": harness.messenger.last_code(), "remember_device": True}
    verified = await harness.client.post("/api/respond/verify", json=body)
    assert verified.status_code == 200, verified.text
    return bearer(verified.json()["provider_token"])


async def test_a_corrected_email_ends_the_link_the_session_and_the_remembered_device_of_the_old_one(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    link = await _link(harness, practice, note_id)
    session = await _verified(harness, link)

    await _save(harness, practice, email=CORRECTED)

    assert harness.messenger.sent[-1] == (PROVIDER_EMAIL, NOTICE)
    assert (await harness.client.post("/api/respond/open", json={"token": link})).status_code == 404
    assert (await harness.client.post("/api/respond/code", json={"token": link})).status_code == 404
    assert (await harness.client.get("/api/respond", headers=session)).status_code == 401
    await send_next_morning_reminders(harness)
    to, _ = harness.messenger.sent[-1]
    opened = await harness.client.post("/api/respond/open", json={"token": harness.messenger.last_fragment()})
    assert to == CORRECTED
    assert (opened.status_code, opened.json()["open_requests"]) == (200, 1)
    assert opened.json()["provider_token"] is None


async def test_the_access_log_names_the_changed_contact_with_both_addresses_masked(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)

    await _save(harness, practice, email=CORRECTED)
    await _save(harness, practice, email=CORRECTED)

    changed = [row for row in await access_rows(harness, practice) if row["action"] == "provider contact changed"]
    assert [row["detail"] for row in changed] == [f"Elena Varga: email {MASKED_EMAIL} to e.{'•' * 24}om"]


async def test_a_change_that_leaves_the_address_alone_keeps_the_link_and_the_session(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    link = await _link(harness, practice, note_id)
    session = await _verified(harness, link)
    sent = len(harness.messenger.sent)

    await _save(harness, practice, email=PROVIDER_EMAIL.upper(), phone="+15555550142", specialty="Cardiology")

    assert len(harness.messenger.sent) == sent
    assert (await harness.client.get("/api/respond", headers=session)).status_code == 200
    opened = await harness.client.post("/api/respond/open", json={"token": link})
    assert opened.json()["provider_token"] is not None


async def test_a_message_keeps_the_masked_address_it_was_sent_to(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _link(harness, practice, note_id)
    async with SessionFactory() as db:
        [message] = (await db.scalars(select(ProviderMessage))).all()
    assert message.sent_to == MASKED_EMAIL


async def test_only_an_admin_reads_a_providers_contact_licence_and_dea_number(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    await _save(
        harness, practice, details={"license_number": "A12345", "license_state": "TX", "taxonomy_code": "207Q00000X"}
    )
    await invite_member(harness, practice, name="Anna Reyes", email="anna@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "anna@lakeside.example.com")

    [seen] = (await harness.client.get("/api/providers", headers=practice.admin)).json()
    [listed] = (await harness.client.get("/api/providers", headers=coder)).json()

    assert (seen["email"], seen["details"]["license_number"]) == (PROVIDER_EMAIL, "A12345")
    assert (listed["email"], listed["phone"], listed["name"]) == (None, None, "Elena Varga")
    hidden = [listed["details"][name] for name in ("license_number", "license_state", "dea_number")]
    assert hidden == [None, None, None]
    assert listed["details"]["taxonomy_code"] == "207Q00000X"
