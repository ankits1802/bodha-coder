from __future__ import annotations

from dataclasses import replace

from httpx import Response
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import PracticeMembership, User
from tests.builders import Harness, Practice, accept_invite, sign_in
from tests.fakes import signature_data_url

VARGA = "varga@clinic.example.com"
OKAFOR = "okafor@clinic.example.com"
QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
ANSWERS = [{"key": "dx:N18.30", "choice": "Yes"}]
VARGA_BODY = {"name": "Elena Varga", "credential": "MD", "place_code": "11", "email": VARGA}


def sign_in_path(provider_id: str, suffix: str = "") -> str:
    return f"/api/providers/{provider_id}/sign-in{suffix}"


async def invite_to_sign_in(harness: Harness, practice: Practice, provider_id: str | None = None) -> Response:
    return await harness.client.post(sign_in_path(provider_id or practice.provider_id), headers=practice.admin)


async def provider_account(harness: Harness, practice: Practice) -> dict[str, str]:
    invited = await invite_to_sign_in(harness, practice)
    assert invited.status_code == 204, invited.text
    await accept_invite(harness)
    return await sign_in(harness.client, VARGA, secret_box=practice.secrets)


async def sign_in_status(harness: Harness, practice: Practice) -> dict[str, str | None]:
    listed = await harness.client.get("/api/providers", headers=practice.admin)
    assert listed.status_code == 200, listed.text
    return {row["name"]: row["sign_in"] for row in listed.json()}


async def sign_in_emails(harness: Harness, headers: dict[str, str]) -> dict[str, str | None]:
    listed = await harness.client.get("/api/providers", headers=headers)
    assert listed.status_code == 200, listed.text
    return {row["name"]: row["sign_in_email"] for row in listed.json()}


async def second_provider(harness: Harness, practice: Practice, *, email: str = OKAFOR) -> Practice:
    body = {"name": "Amara Okafor", "credential": "NP", "place_code": "11", "email": email}
    added = await harness.client.post("/api/providers", headers=practice.admin, json=body)
    assert added.status_code == 200, added.text
    return replace(practice, provider_id=added.json()["id"])


async def ask_questions(harness: Harness, practice: Practice, note_id: str) -> str:
    body = {"questions": [QUESTION], "channel": "email"}
    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert asked.status_code == 200, asked.text
    return asked.json()["request_id"]


async def account_signature(harness: Harness, provider: dict[str, str]) -> str:
    body = {"source": "typed", "typed_name": "Elena Varga", "image": signature_data_url()}
    drafted = await harness.client.post("/api/my-notes/signature/drafts", headers=provider, json=body)
    assert drafted.status_code == 200, drafted.text
    return drafted.json()["id"]


async def my_notes(harness: Harness, provider: dict[str, str]) -> dict:
    response = await harness.client.get("/api/my-notes", headers=provider)
    assert response.status_code == 200, response.text
    return response.json()


async def provider_memberships(email: str = VARGA) -> list[PracticeMembership]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(PracticeMembership)
            .join(User, User.id == PracticeMembership.user_id)
            .where(User.email == email)
            .order_by(PracticeMembership.created_at)
        )
        return list(rows.all())
