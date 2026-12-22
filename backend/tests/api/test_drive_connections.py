from __future__ import annotations

import logging

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text

from app.adapters.google_drive_auth import DriveAccount, DriveAuthUnavailable
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models.drive import DriveConnection
from tests.api.membership_helpers import (
    REFRESH,
    RIVERBEND_ADMIN,
    SAM,
    access_log,
    bearer,
    signed_in,
    switch,
    two_practices,
)
from tests.builders import practice_with_member, practice_with_provider, sign_in
from tests.drive_fakes import ACCOUNT, CODE, LIFETIME, MINTED, REFRESH_TOKEN, REFUSED_CODE, FakeDriveAuth, set_up_drive

CONNECTION = "/api/drive/connection"
ACCESS = f"{CONNECTION}/access-token"
CODER = "coder@lakeside.example.com"
DISCONNECTED = {"connected": False, "email": None}
CONNECTED = {"connected": True, "email": ACCOUNT.email}
PURGE_DEFINITION = "SELECT pg_get_functiondef(CAST('bodha_purge_practice(text, integer)' AS regprocedure))"


@pytest.fixture
def drive(harness, monkeypatch) -> FakeDriveAuth:
    return set_up_drive(monkeypatch)


async def connections() -> list[DriveConnection]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(DriveConnection).order_by(DriveConnection.created_at))).all())


async def test_connecting_once_seals_the_lasting_token_and_names_the_account(harness, drive):
    practice = await practice_with_provider(harness)

    connected = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})
    status = await harness.client.get(CONNECTION, headers=practice.admin)

    assert (connected.status_code, connected.json(), status.json()) == (200, CONNECTED, CONNECTED)
    [row] = await connections()
    assert row.sealed_refresh_token.startswith("v1:")
    assert REFRESH_TOKEN not in row.sealed_refresh_token
    assert (row.google_subject, row.revoked_at, row.scope) == (ACCOUNT.subject, None, " ".join(drive.scopes))
    actions = [(entry["action"], entry["detail"]) for entry in await access_log(harness, practice.admin)]
    assert ("connected Google Drive", ACCOUNT.email) in actions


async def test_the_server_mints_a_short_lived_token_and_never_returns_the_lasting_one(harness, drive):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    minted = await harness.client.get(ACCESS, headers=practice.admin)

    assert (minted.status_code, minted.json()) == (200, {"access_token": MINTED, "expires_in": LIFETIME})
    assert drive.refreshed == [REFRESH_TOKEN]
    assert minted.headers["cache-control"].startswith("no-store")
    [row] = await connections()
    assert row.last_used_at is not None


async def test_no_lasting_token_and_nothing_kept_asks_to_connect_again_and_drops_the_grant(harness, drive):
    drive.refresh_token = None
    practice = await practice_with_provider(harness)

    answer = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert (answer.status_code, answer.json()["error"]) == (409, "drive_consent_again")
    assert drive.revoked == drive.issued
    assert await connections() == []


async def test_no_lasting_token_keeps_the_one_this_person_already_holds_for_that_account(harness, drive):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    assert (await harness.client.post(CONNECTION, headers=sam.headers, json={"code": CODE})).status_code == 200
    riverbend = bearer((await switch(harness, sam, both.riverbend.id)).json())
    drive.refresh_token = None

    answer = await harness.client.post(CONNECTION, headers=riverbend, json={"code": CODE})
    minted = await harness.client.get(ACCESS, headers=riverbend)

    assert (answer.status_code, answer.json()) == (200, CONNECTED)
    assert (minted.status_code, drive.refreshed, drive.revoked) == (200, [REFRESH_TOKEN], [])
    assert {row.practice_id for row in await connections()} == {both.lakeside.id, both.riverbend.id}


async def test_another_persons_token_for_the_same_account_is_never_borrowed_nor_ended(harness, drive):
    practice = await practice_with_member(harness, name="Casey Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER)
    assert (await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})).status_code == 200
    drive.refresh_token = None

    answer = await harness.client.post(CONNECTION, headers=coder, json={"code": CODE})
    minted = await harness.client.get(ACCESS, headers=practice.admin)

    assert (answer.status_code, answer.json()["error"]) == (409, "drive_account_in_use")
    assert drive.revoked == []
    assert (await harness.client.get(CONNECTION, headers=coder)).json() == DISCONNECTED
    assert (minted.status_code, drive.refreshed) == (200, [REFRESH_TOKEN])
    [row] = await connections()
    assert (row.revoked_at, row.sealed_refresh_token is not None) == (None, True)


async def test_a_google_account_connected_in_another_practice_is_left_connected(harness, drive):
    lakeside = await practice_with_provider(harness)
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email=RIVERBEND_ADMIN)
    assert (await harness.client.post(CONNECTION, headers=lakeside.admin, json={"code": CODE})).status_code == 200
    drive.refresh_token = None

    answer = await harness.client.post(CONNECTION, headers=riverbend.admin, json={"code": CODE})

    assert (answer.status_code, answer.json()["error"]) == (409, "drive_account_in_use")
    assert drive.revoked == []
    assert (await harness.client.get(CONNECTION, headers=lakeside.admin)).json() == CONNECTED
    assert {row.practice_id for row in await connections()} == {lakeside.id}


async def test_a_connection_another_person_ended_holds_no_google_account(harness, drive):
    practice = await practice_with_member(harness, name="Casey Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})
    await harness.client.delete(CONNECTION, headers=practice.admin)
    drive.refresh_token = None

    answer = await harness.client.post(CONNECTION, headers=coder, json={"code": CODE})

    assert (answer.status_code, answer.json()["error"]) == (409, "drive_consent_again")
    assert drive.revoked == [REFRESH_TOKEN, drive.issued[-1]]


async def test_google_ending_the_grant_marks_the_connection_revoked_and_asks_to_connect_again(harness, drive):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})
    drive.refused.add(REFRESH_TOKEN)

    first = await harness.client.get(ACCESS, headers=practice.admin)
    again = await harness.client.get(ACCESS, headers=practice.admin)

    assert (first.status_code, first.json()["error"]) == (409, "drive_not_connected")
    assert (again.status_code, again.json()["error"]) == (409, "drive_not_connected")
    assert drive.refreshed == [REFRESH_TOKEN]
    [row] = await connections()
    assert (row.revoked_reason, row.sealed_refresh_token, row.revoked_at is not None) == ("refused", None, True)
    assert (await harness.client.get(CONNECTION, headers=practice.admin)).json() == DISCONNECTED


async def test_disconnecting_revokes_at_google_and_keeps_the_row_revoked(harness, drive):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    answer = await harness.client.delete(CONNECTION, headers=practice.admin)

    assert (answer.status_code, answer.json()) == (200, DISCONNECTED)
    assert drive.revoked == [REFRESH_TOKEN]
    [row] = await connections()
    assert (row.revoked_reason, row.sealed_refresh_token) == ("disconnected", None)
    assert (await harness.client.get(ACCESS, headers=practice.admin)).json()["error"] == "drive_not_connected"
    actions = [entry["action"] for entry in await access_log(harness, practice.admin)]
    assert "disconnected Google Drive" in actions


async def test_disconnecting_one_practice_leaves_the_grant_another_practice_still_uses(harness, drive):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    await harness.client.post(CONNECTION, headers=sam.headers, json={"code": CODE})
    riverbend = bearer((await switch(harness, sam, both.riverbend.id)).json())
    await harness.client.post(CONNECTION, headers=riverbend, json={"code": CODE})

    assert (await harness.client.delete(CONNECTION, headers=riverbend)).json() == DISCONNECTED

    assert drive.revoked == []
    live = {row.practice_id for row in await connections() if row.revoked_at is None}
    assert live == {both.lakeside.id}


async def test_a_token_no_key_can_open_is_still_disconnected(harness, drive, monkeypatch):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})
    monkeypatch.setattr(get_settings(), "drive_token_encryption_key", Fernet.generate_key().decode())

    answer = await harness.client.delete(CONNECTION, headers=practice.admin)

    assert (answer.status_code, answer.json(), drive.revoked) == (200, DISCONNECTED, [])
    [row] = await connections()
    assert row.revoked_reason == "disconnected"


async def test_connecting_again_replaces_the_live_connection(harness, drive):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    answer = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert answer.status_code == 200
    first, second = await connections()
    assert (first.revoked_reason, second.revoked_reason, second.sealed_refresh_token is not None) == (
        "replaced",
        None,
        True,
    )


async def test_a_refused_code_is_invalid_and_stores_nothing(harness, drive):
    practice = await practice_with_provider(harness)

    answer = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": REFUSED_CODE})

    assert answer.status_code == 422
    assert await connections() == []


async def test_a_grant_without_drive_access_is_refused(harness, drive):
    drive.scopes = frozenset({"openid"})
    practice = await practice_with_provider(harness)

    answer = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert answer.status_code == 422
    assert await connections() == []


async def test_the_lasting_token_never_reaches_an_answer_or_the_logs(harness, drive, caplog):
    caplog.set_level(logging.DEBUG)
    practice = await practice_with_provider(harness)
    answers = [
        await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE}),
        await harness.client.get(CONNECTION, headers=practice.admin),
        await harness.client.get(ACCESS, headers=practice.admin),
        await harness.client.delete(CONNECTION, headers=practice.admin),
    ]

    assert all(REFRESH_TOKEN not in answer.text for answer in answers)
    assert REFRESH_TOKEN not in caplog.text
    assert CODE not in caplog.text


async def test_each_person_sees_and_uses_only_their_own_connection(harness, drive):
    practice = await practice_with_member(harness, name="Casey Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert (await harness.client.get(CONNECTION, headers=coder)).json() == DISCONNECTED
    assert (await harness.client.get(ACCESS, headers=coder)).json()["error"] == "drive_not_connected"
    assert (await harness.client.delete(CONNECTION, headers=coder)).json() == DISCONNECTED
    assert (drive.revoked, drive.refreshed) == ([], [])


@pytest.mark.parametrize(
    ("method", "path"), [("GET", CONNECTION), ("POST", CONNECTION), ("DELETE", CONNECTION), ("GET", ACCESS)]
)
async def test_every_drive_route_needs_a_session(harness, drive, method, path):
    answer = await harness.client.request(method, path, json={"code": CODE} if method == "POST" else None)

    assert answer.status_code == 401


async def test_the_lasting_connection_waits_for_its_key_and_the_client_secret(harness, drive, monkeypatch):
    practice = await practice_with_provider(harness)
    monkeypatch.setattr(get_settings(), "drive_token_encryption_key", None)

    answer = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert (answer.status_code, drive.issued) == (503, [])


@pytest.mark.parametrize("ending", ["removed", "leaves"])
async def test_a_connection_ends_with_the_persons_place_in_that_practice_only(harness, drive, ending):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    for practice in (both.lakeside, both.riverbend):
        switched = await switch(harness, sam, practice.id)
        sam.headers, sam.refresh = bearer(switched.json()), harness.client.cookies.get("bodha_refresh", **REFRESH)
        connected = await harness.client.post(CONNECTION, headers=sam.headers, json={"code": CODE})
        assert connected.status_code == 200, connected.text

    if ending == "removed":
        ended = await harness.client.delete(f"/api/team/{both.sam_id}", headers=both.lakeside.admin)
    else:
        ended = await harness.client.post(f"/api/auth/practices/{both.lakeside.id}/leave", headers=sam.headers)

    assert ended.status_code == 204, ended.text
    rows = {row.practice_id: row for row in await connections()}
    left, kept = rows[both.lakeside.id], rows[both.riverbend.id]
    assert (left.sealed_refresh_token, left.revoked_reason) == (None, "disconnected")
    assert kept.sealed_refresh_token is not None
    assert ("disconnected Google Drive", ACCOUNT.email) in [
        (entry["action"], entry["detail"]) for entry in await access_log(harness, both.lakeside.admin)
    ]


async def test_a_purged_practice_takes_its_drive_connections_with_it():
    async with SessionFactory() as db:
        definition = await db.scalar(text(PURGE_DEFINITION))

    drive_step = definition.index("DELETE FROM drive_connections WHERE practice_id = $1")
    assert drive_step < definition.index("'DELETE FROM notes WHERE practice_id = $1'")


async def test_removing_a_person_ends_their_connection_here_and_at_google(harness, drive):
    practice = await practice_with_member(harness, name="Casey Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER)
    await harness.client.post(CONNECTION, headers=coder, json={"code": CODE})
    [row] = await connections()

    removed = await harness.client.delete(f"/api/team/{row.user_id}", headers=practice.admin)

    assert removed.status_code == 204, removed.text
    [row] = await connections()
    assert (row.revoked_reason, row.sealed_refresh_token) == ("disconnected", None)
    assert drive.revoked == [REFRESH_TOKEN]
    entries = [(entry["action"], entry["detail"]) for entry in await access_log(harness, practice.admin)]
    assert ("disconnected Google Drive", ACCOUNT.email) in entries


async def test_leaving_one_practice_keeps_the_grant_the_other_practice_still_uses(harness, drive):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    await harness.client.post(CONNECTION, headers=sam.headers, json={"code": CODE})
    riverbend = bearer((await switch(harness, sam, both.riverbend.id)).json())
    await harness.client.post(CONNECTION, headers=riverbend, json={"code": CODE})

    left = await harness.client.post(f"/api/auth/practices/{both.lakeside.id}/leave", headers=riverbend)

    assert left.status_code == 204, left.text
    assert {row.practice_id: row.revoked_reason for row in await connections()} == {
        both.lakeside.id: "disconnected",
        both.riverbend.id: None,
    }
    assert drive.revoked == []


async def test_connecting_another_google_account_ends_the_earlier_accounts_grant(harness, drive):
    practice = await practice_with_provider(harness)
    await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})
    drive.who = DriveAccount("second@example.com", "20000000000000000001")
    drive.refresh_token = "synthetic-second-token"

    again = await harness.client.post(CONNECTION, headers=practice.admin, json={"code": CODE})

    assert again.json() == {"connected": True, "email": "second@example.com"}
    assert drive.revoked == [REFRESH_TOKEN]


async def test_a_person_is_removed_even_when_google_cannot_be_reached(harness, drive, monkeypatch):
    practice = await practice_with_member(harness, name="Casey Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER)
    await harness.client.post(CONNECTION, headers=coder, json={"code": CODE})
    [row] = await connections()

    async def unreachable(token: str) -> None:
        raise DriveAuthUnavailable("Google could not be reached")

    monkeypatch.setattr(drive, "revoke", unreachable)

    assert (await harness.client.delete(f"/api/team/{row.user_id}", headers=practice.admin)).status_code == 204
    [row] = await connections()
    assert row.sealed_refresh_token is None
