from __future__ import annotations

from datetime import timedelta

from httpx import Response
from sqlalchemy import func, select, update

from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import AddendumRequest, Provider, ProviderMessage, utcnow
from app.models import Practice as PracticeRow
from app.services.attestations import LEVEL_ATTESTATION
from app.services.provider_mail import next_daily_send
from app.services.provider_messages import send_due_messages
from tests.builders import DOCUMENTED, Harness, Practice, maintenance, read_next_note, reviewed_note, upload_note
from tests.fakes import NOTE_TEXT, signature_data_url

KEEP_I10 = {"choices": {"dx:I10": "keep"}}
TEXT_ONLY_PHONE = "+15555550142"
TWILIO = {
    "twilio_account_sid": "AC00000000000000000000000000000000",
    "twilio_auth_token": "test-only",
    "twilio_from": "+18885550100",
}


def texts_on(monkeypatch) -> None:
    for name, value in {"app_environment": "production", "sms_transport": "twilio", **TWILIO}.items():
        monkeypatch.setattr(get_settings(), name, value)


def texts_off(monkeypatch) -> None:
    for name, value in {"app_environment": "production", "sms_transport": "outbox"}.items():
        monkeypatch.setattr(get_settings(), name, value)


async def text_only_provider(provider_id: str) -> None:
    async with SessionFactory() as db:
        changed = {"channel": "sms", "phone": TEXT_ONLY_PHONE, "email": None}
        await db.execute(update(Provider).where(Provider.id == provider_id).values(**changed))
        await db.commit()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def decide(harness: Harness, practice: Practice, note_id: str, body: dict) -> Response:
    return await harness.client.put(f"/api/notes/{note_id}/decisions", headers=practice.admin, json=body)


async def keep_i10_with_reason(harness: Harness, practice: Practice, note_id: str) -> Response:
    return await decide(harness, practice, note_id, {**KEEP_I10, "reasons": {"dx:I10": DOCUMENTED}})


async def approve(harness: Harness, practice: Practice, note_id: str) -> Response:
    return await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)


async def provider_signature(harness: Harness, provider: dict[str, str], *, source: str = "typed") -> str:
    body = {"source": source, "typed_name": "Elena Varga", "image": signature_data_url()}
    drafted = await harness.client.post("/api/respond/signature/drafts", headers=provider, json=body)
    assert drafted.status_code == 200, drafted.text
    return drafted.json()["id"]


async def note_detail(harness: Harness, practice: Practice, note_id: str) -> dict:
    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()


async def access_rows(harness: Harness, practice: Practice) -> list[dict]:
    return (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]


REVIEW_SETTINGS = {
    "ask_raise_approval": False,
    "ask_lower_acceptance": True,
    "sample_percent_correct": 5,
    "sample_percent_lower": 10,
    "sample_pass_percent": 95,
    "count_multiple_morbidities": True,
    "auto_assign": False,
    "auto_assign_coders": [],
}


async def review_settings(harness: Harness, practice: Practice, **changes) -> Response:
    return await harness.client.put(
        "/api/practice/review-settings", headers=practice.admin, json={**REVIEW_SETTINGS, **changes}
    )


async def turn_on_level_confirmation(harness: Harness, practice: Practice) -> Response:
    return await review_settings(harness, practice)


async def provider_session(harness: Harness, link_token: str, *, wrong_first: bool = False) -> dict[str, str]:
    await harness.client.post("/api/respond/code", json={"token": link_token})
    code = harness.messenger.last_code()
    if wrong_first:
        wrong = "000000" if code != "000000" else "111111"
        refused = await harness.client.post("/api/respond/verify", json={"token": link_token, "code": wrong})
        assert refused.status_code == 401
    verified = await harness.client.post("/api/respond/verify", json={"token": link_token, "code": code})
    assert verified.status_code == 200, verified.text
    return bearer(verified.json()["provider_token"])


async def provider_requests(harness: Harness, provider: dict[str, str]) -> list[dict]:
    response = await harness.client.get("/api/respond", headers=provider)
    assert response.status_code == 200, response.text
    return response.json()["requests"]


async def level_request(harness: Harness, provider: dict[str, str]) -> dict:
    [level] = [item for item in await provider_requests(harness, provider) if item["purpose"] == "level_change"]
    return level


async def answer_level(harness: Harness, provider: dict[str, str], request_id: str, answer: str) -> Response:
    body = {
        "request_id": request_id,
        "answer": answer,
        "confirmed": True,
        "attestation": LEVEL_ATTESTATION,
        "signature_id": await provider_signature(harness, provider),
    }
    return await harness.client.post("/api/respond/level-change", headers=provider, json=body)


async def asked_about_lower_level(harness: Harness, icd_catalog) -> tuple[Practice, str, dict[str, str]]:
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200
    await keep_i10_with_reason(harness, practice, note_id)
    assert (await approve(harness, practice, note_id)).status_code == 200
    return practice, note_id, await provider_session(harness, harness.messenger.last_fragment())


async def answered_lower_level(harness: Harness, icd_catalog, answer: str) -> tuple[Practice, str]:
    practice, note_id, provider = await asked_about_lower_level(harness, icd_catalog)
    answered = await answer_level(harness, provider, (await level_request(harness, provider))["id"], answer)
    assert answered.status_code == 200, answered.text
    return practice, note_id


async def sign_answers(
    harness: Harness, provider: dict[str, str], request_id: str, answers: list[dict], *, wording: str | None = None
) -> Response:
    body = {
        "items": [{"request_id": request_id, "answers": answers, "wording": wording}],
        "confirmed": True,
        "signature_id": await provider_signature(harness, provider),
    }
    return await harness.client.post("/api/respond", headers=provider, json=body)


async def send_morning_messages(harness: Harness) -> int:
    async with SessionFactory() as db:
        due = await db.scalar(select(func.max(AddendumRequest.notify_at)))
        return await send_due_messages(db, harness.messenger, due + timedelta(minutes=30))


async def send_next_morning_reminders(harness: Harness) -> int:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(ProviderMessage).values(created_at=ProviderMessage.created_at - timedelta(days=2)))
        await db.commit()
    async with SessionFactory() as db:
        zone = await db.scalar(select(PracticeRow.time_zone).limit(1))
        morning = next_daily_send(utcnow(), zone_named(zone)) + timedelta(minutes=30)
        return await send_due_messages(db, harness.messenger, morning)


async def read_note_for(harness: Harness, icd_catalog, practice: Practice, file_name: str) -> str:
    upload = await upload_note(harness, practice, file_name=file_name, body=f"{NOTE_TEXT} {file_name}")
    assert upload.status_code == 200, upload.text
    await read_next_note(harness, icd_catalog)
    listing = await harness.client.get(
        "/api/notes", headers=practice.admin, params={"batch_id": upload.json()["batch_id"]}
    )
    return listing.json()["items"][0]["id"]
