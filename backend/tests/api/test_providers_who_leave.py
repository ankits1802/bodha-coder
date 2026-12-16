from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, ProviderDevice
from app.models import Practice as PracticeRecord
from tests.api.review_helpers import bearer
from tests.builders import reviewed_note

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
VARGA = {"name": "Elena Varga", "credential": "MD", "place_code": "11", "email": "varga@clinic.example.com"}
NOT_VALID = (404, "this link is not valid")
ENDED = (401, "verification expired")
REFUSED = [NOT_VALID, NOT_VALID, NOT_VALID, ENDED, ENDED]


async def asked(harness, practice, note_id) -> tuple[str, str]:
    body = {"questions": [QUESTION], "channel": "email"}
    response = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)
    assert response.status_code == 200, response.text
    return response.json()["request_id"], harness.messenger.last_fragment()


async def verified_on_a_remembered_device(harness, link: str) -> dict[str, str]:
    await harness.client.post("/api/respond/code", json={"token": link})
    body = {"token": link, "code": harness.messenger.last_code(), "remember_device": True}
    answer = await harness.client.post("/api/respond/verify", json=body)
    assert answer.status_code == 200, answer.text
    return bearer(answer.json()["provider_token"])


async def answers_to(harness, link: str, session: dict[str, str]) -> list[tuple[int, str]]:
    replies = [
        await harness.client.post("/api/respond/open", json={"token": link}),
        await harness.client.post("/api/respond/code", json={"token": link}),
        await harness.client.post("/api/respond/verify", json={"token": link, "code": "000000"}),
        await harness.client.get("/api/respond", headers=session),
        await harness.client.post("/api/respond/renew", headers=session),
    ]
    return [(reply.status_code, reply.json()["message"]) for reply in replies]


async def request_and_devices(request_id: str) -> tuple[str, list[ProviderDevice]]:
    async with SessionFactory() as db:
        request = await db.get_one(AddendumRequest, request_id)
        devices = (await db.scalars(select(ProviderDevice))).all()
    return request.status, list(devices)


async def test_a_provider_made_inactive_loses_their_links_remembered_devices_and_open_requests(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    request_id, link = await asked(harness, practice, note_id)
    session = await verified_on_a_remembered_device(harness, link)

    inactive = await harness.client.put(
        f"/api/providers/{practice.provider_id}", headers=practice.admin, json={**VARGA, "active": False}
    )

    assert inactive.status_code == 204, inactive.text
    assert await answers_to(harness, link, session) == REFUSED
    status, devices = await request_and_devices(request_id)
    assert status == "cancelled"
    assert devices and all(device.revoked_at is not None for device in devices)


async def test_a_removed_provider_loses_their_links_remembered_devices_and_open_requests(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    request_id, link = await asked(harness, practice, note_id)
    session = await verified_on_a_remembered_device(harness, link)

    removed = await harness.client.delete(f"/api/providers/{practice.provider_id}", headers=practice.admin)

    assert removed.status_code == 200, removed.text
    assert await answers_to(harness, link, session) == REFUSED
    status, devices = await request_and_devices(request_id)
    assert status == "cancelled"
    assert devices and all(device.revoked_at is not None for device in devices)


async def test_provider_links_work_only_while_the_practice_is_open(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await asked(harness, practice, note_id)
    session = await verified_on_a_remembered_device(harness, link)

    async with SessionFactory() as db:
        await db.execute(update(PracticeRecord).where(PracticeRecord.id == practice.id).values(status="blocked"))
        await db.commit()

    assert await answers_to(harness, link, session) == REFUSED
