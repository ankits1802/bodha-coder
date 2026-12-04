import asyncio
from datetime import timedelta

from sqlalchemy import select

from app.core.db import SessionFactory
from app.core.security import issue_token, read_token
from app.models import ProviderDevice, utcnow
from app.services.provider_links import MAX_CODE_ATTEMPTS, SESSION_LIMIT
from tests.api.review_helpers import access_rows, bearer, provider_requests, sign_answers
from tests.builders import reviewed_note

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
DEVICE_COOKIE = "bodha_provider_device"


async def _ask(harness, practice, note_id) -> tuple[str, str]:
    response = await harness.client.post(
        f"/api/notes/{note_id}/ask", headers=practice.admin, json={"questions": [QUESTION], "channel": "email"}
    )
    assert response.status_code == 200, response.text
    return response.json()["request_id"], harness.messenger.last_fragment()


async def _verify(harness, link: str, *, remember: bool) -> dict[str, str]:
    await harness.client.post("/api/respond/code", json={"token": link})
    body = {"token": link, "code": harness.messenger.last_code(), "remember_device": remember}
    verified = await harness.client.post("/api/respond/verify", json=body)
    assert verified.status_code == 200, verified.text
    return bearer(verified.json()["provider_token"])


async def _open(harness, link: str) -> dict:
    opened = await harness.client.post("/api/respond/open", json={"token": link})
    assert opened.status_code == 200, opened.text
    return opened.json()


async def test_an_open_link_names_the_practice_and_asks_for_a_code_with_no_patient_details(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)

    state = await _open(harness, link)

    assert state == {
        "practice_name": "Lakeside",
        "provider_name": "Elena Varga, MD",
        "open_requests": 1,
        "closed": [],
        "can_verify": True,
        "provider_token": None,
    }
    actions = [(row["action"], row["note_id"]) for row in await access_rows(harness, practice)]
    assert ("opened request link", note_id) in actions
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert detail["requests"][0]["opened_at"] is not None and detail["requests"][0]["verified_at"] is None


async def test_an_answered_link_says_so_at_once_and_still_shows_what_was_signed(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    request_id, link = await _ask(harness, practice, note_id)
    provider = await _verify(harness, link, remember=False)
    assert (
        await sign_answers(harness, provider, request_id, [{"key": "dx:N18.30", "choice": "Yes"}])
    ).status_code == 200

    state = await _open(harness, link)
    later = await _verify(harness, link, remember=False)

    assert (state["open_requests"], state["can_verify"]) == (0, True)
    assert [item["status"] for item in state["closed"]] == ["answered"]
    assert state["closed"][0]["at"] is not None
    [signed] = await provider_requests(harness, later)
    assert (signed["id"], signed["status"]) == (request_id, "answered")
    assert signed["addendum_text"].endswith("CKD, stable: Yes.")


async def test_a_cancelled_link_says_so_and_sends_no_code(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)
    assert (
        await harness.client.post(f"/api/notes/{note_id}/cancel-request", headers=practice.admin)
    ).status_code == 200
    sent_before = len(harness.messenger.sent)

    state = await _open(harness, link)
    code = await harness.client.post("/api/respond/code", json={"token": link})

    assert (state["can_verify"], [item["status"] for item in state["closed"]]) == (False, ["cancelled"])
    assert state["closed"][0]["at"] is not None
    assert (code.status_code, code.json()["message"]) == (409, "this request is closed")
    assert len(harness.messenger.sent) == sent_before
    assert (await harness.client.post("/api/respond/open", json={"token": "not-a-link"})).status_code == 404


async def test_a_remembered_device_skips_the_code_until_it_is_forgotten(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)
    provider = await _verify(harness, link, remember=True)
    assert harness.client.cookies.get(DEVICE_COOKIE)
    codes_sent = len(harness.messenger.sent)

    remembered = await _open(harness, link)
    assert remembered["provider_token"]
    assert len(await provider_requests(harness, bearer(remembered["provider_token"]))) == 1
    assert len(harness.messenger.sent) == codes_sent

    forgotten = await harness.client.post("/api/respond/device/forget", headers=provider)
    assert forgotten.status_code == 204
    harness.client.cookies.clear()
    async with SessionFactory() as db:
        [device] = (await db.scalars(select(ProviderDevice))).all()
    assert device.revoked_at is not None and device.token_hash != remembered["provider_token"]
    assert (await _open(harness, link))["provider_token"] is None
    actions = [row["action"] for row in await access_rows(harness, practice) if row["actor_kind"] == "provider"]
    assert {"remembered this device", "verified by remembered device", "forgot this device"} <= set(actions)


async def test_a_provider_session_can_be_renewed_while_it_is_valid(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)
    provider = await _verify(harness, link, remember=False)

    renewed = await harness.client.post("/api/respond/renew", headers=provider)

    assert renewed.status_code == 200, renewed.text
    assert len(await provider_requests(harness, bearer(renewed.json()["provider_token"]))) == 1
    assert (await harness.client.post("/api/respond/renew", headers=bearer("nonsense"))).status_code == 401


async def test_wrong_codes_sent_at_once_still_use_up_the_five_tries(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)
    await harness.client.post("/api/respond/code", json={"token": link})
    code = harness.messenger.last_code()
    wrong = "000000" if code != "000000" else "111111"

    replies = await asyncio.gather(
        *(harness.client.post("/api/respond/verify", json={"token": link, "code": wrong}) for _ in range(8))
    )
    right = await harness.client.post("/api/respond/verify", json={"token": link, "code": code})

    assert [reply.status_code for reply in replies] == [401] * 8
    assert [reply.json()["message"] for reply in replies].count("that code is not correct") == MAX_CODE_ATTEMPTS
    assert (right.status_code, right.json()["message"]) == (401, "ask for a new code")


async def test_a_provider_session_is_renewed_only_within_twelve_hours_of_the_code(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    _, link = await _ask(harness, practice, note_id)
    provider = await _verify(harness, link, remember=False)
    claims = read_token(provider["Authorization"].removeprefix("Bearer "), "provider")
    kept = {"prc": claims["prc"], "lnk": claims["lnk"]}

    def signed_in(ago: timedelta) -> dict[str, str]:
        moment = int((utcnow() - ago).timestamp())
        return bearer(issue_token("provider", claims["sub"], 60, ath=moment, **kept))

    renewed = await harness.client.post("/api/respond/renew", headers=provider)
    late = await harness.client.post("/api/respond/renew", headers=signed_in(SESSION_LIMIT - timedelta(minutes=30)))
    ended = await harness.client.post("/api/respond/renew", headers=signed_in(SESSION_LIMIT + timedelta(minutes=1)))

    assert read_token(renewed.json()["provider_token"], "provider")["ath"] == claims["ath"]
    late_claims = read_token(late.json()["provider_token"], "provider")
    assert late_claims["exp"] <= late_claims["ath"] + SESSION_LIMIT.total_seconds()
    assert (ended.status_code, ended.json()["message"]) == (401, "verification expired")
