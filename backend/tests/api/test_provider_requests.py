from sqlalchemy import func, select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, SigningEvent
from tests.api.review_helpers import provider_requests, provider_signature, read_note_for
from tests.builders import maintenance, practice_with_provider

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
MARISOL = "2026-11-25 - REYES MARISOL - 99215 - Progress.pdf"
JONAH = "2026-11-25 - PIKE JONAH - 99215 - Progress.pdf"
YES = [{"key": "dx:N18.30", "choice": "Yes"}]


async def _ask(harness, practice, note_id) -> tuple[str, str]:
    response = await harness.client.post(
        f"/api/notes/{note_id}/ask", headers=practice.admin, json={"questions": [QUESTION], "channel": "email"}
    )
    assert response.status_code == 200, response.text
    return response.json()["request_id"], harness.messenger.last_fragment()


async def _provider_session(harness, link_token: str) -> dict[str, str]:
    await harness.client.post("/api/respond/code", json={"token": link_token})
    verified = await harness.client.post(
        "/api/respond/verify", json={"token": link_token, "code": harness.messenger.last_code()}
    )
    assert verified.status_code == 200, verified.text
    return {"Authorization": f"Bearer {verified.json()['provider_token']}"}


async def _change_request(request_id: str, **values) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(AddendumRequest).where(AddendumRequest.id == request_id).values(**values))
        await db.commit()


async def _listed(harness, provider) -> list[tuple[str, str | None, str]]:
    return [
        (item["id"], item["patient"]["name"], item["status"]) for item in await provider_requests(harness, provider)
    ]


async def test_one_sitting_answers_every_open_request_and_signs_each_as_its_own_record(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    first = await read_note_for(harness, icd_catalog, practice, MARISOL)
    second = await read_note_for(harness, icd_catalog, practice, JONAH)
    first_id, first_link = await _ask(harness, practice, first)
    second_id, _ = await _ask(harness, practice, second)
    provider = await _provider_session(harness, first_link)

    assert await _listed(harness, provider) == [(first_id, "Reyes Marisol", "sent"), (second_id, "Pike Jonah", "sent")]
    body = {
        "items": [
            {"request_id": first_id, "answers": YES},
            {"request_id": second_id, "answers": [{"key": "dx:N18.30", "choice": "Other", "comment": "Stage 3b"}]},
        ],
        "confirmed": True,
        "signature_id": await provider_signature(harness, provider),
    }
    signed = await harness.client.post("/api/respond", headers=provider, json=body)

    assert signed.status_code == 200, signed.text
    texts = {item["request_id"]: item["addendum_text"] for item in signed.json()["signed"]}
    assert texts[first_id].endswith("CKD, stable: Yes.")
    assert texts[second_id].endswith("CKD, stable: Stage 3b.")
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count()).select_from(SigningEvent)) == 2
    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    signers = sorted(e["note_id"] for e in log if e["action"] == "signed addendum" and e["actor_kind"] == "provider")
    assert signers == sorted([first, second])


async def test_another_provider_s_or_another_practice_s_requests_never_join_the_session(harness, icd_catalog):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    first = await read_note_for(harness, icd_catalog, lakeside, MARISOL)
    second = await read_note_for(harness, icd_catalog, lakeside, JONAH)
    elsewhere = await read_note_for(harness, icd_catalog, hillside, JONAH)
    first_id, first_link = await _ask(harness, lakeside, first)
    second_id, _ = await _ask(harness, lakeside, second)
    elsewhere_id, _ = await _ask(harness, hillside, elsewhere)
    colleague = await harness.client.post(
        "/api/providers",
        headers=lakeside.admin,
        json={"name": "Omar Haddad", "credential": "DO", "email": "haddad@clinic.example.com"},
    )
    assert colleague.status_code == 200, colleague.text
    await _change_request(second_id, provider_id=colleague.json()["id"])
    await _change_request(elsewhere_id, provider_id=lakeside.provider_id)
    provider = await _provider_session(harness, first_link)

    assert await _listed(harness, provider) == [(first_id, "Reyes Marisol", "sent")]
    for stranger in (second_id, elsewhere_id):
        drafted = await harness.client.put(
            f"/api/respond/requests/{stranger}/draft", headers=provider, json={"answers": YES}
        )
        assert drafted.status_code == 404


async def test_closed_requests_are_left_out_of_the_sitting(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    first = await read_note_for(harness, icd_catalog, practice, MARISOL)
    second = await read_note_for(harness, icd_catalog, practice, JONAH)
    first_id, first_link = await _ask(harness, practice, first)
    second_id, _ = await _ask(harness, practice, second)
    await _change_request(second_id, status="cancelled")
    provider = await _provider_session(harness, first_link)

    assert await _listed(harness, provider) == [(first_id, "Reyes Marisol", "sent")]


async def test_a_draft_is_kept_on_the_server_and_previewed_as_the_provider_s_statement(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id = await read_note_for(harness, icd_catalog, practice, MARISOL)
    request_id, link = await _ask(harness, practice, note_id)
    provider = await _provider_session(harness, link)

    saved = await harness.client.put(
        f"/api/respond/requests/{request_id}/draft",
        headers=provider,
        json={"answers": [{"key": "dx:N18.30", "choice": "Yes", "comment": "Stage 3a, eGFR 38."}]},
    )
    again = await _provider_session(harness, link)
    [shown] = await provider_requests(harness, again)

    assert saved.status_code == 200, saved.text
    assert saved.json()["preview"].endswith("for the visit of 25 Nov 2026:\nCKD, stable: Yes. Stage 3a, eGFR 38.")
    assert shown["draft"]["answers"] == [{"key": "dx:N18.30", "choice": "Yes", "comment": "Stage 3a, eGFR 38."}]
    assert shown["preview"] == saved.json()["preview"]
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert [text["source"] for text in detail["texts"]] == ["document"]
