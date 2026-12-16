from app.core.deps import SESSION_CLAIM
from app.core.security import read_token
from tests.api.membership_helpers import SAM, bearer, signed_in, switch, two_practices
from tests.builders import practice_with_provider, sign_in

ADMIN = "admin@lakeside.example.com"


async def test_an_access_token_names_its_session_and_stops_when_that_session_signs_out(harness):
    practice = await practice_with_provider(harness)
    admin = await sign_in(harness.client, ADMIN, secret_box=practice.secrets)
    claims = read_token(admin["Authorization"].removeprefix("Bearer "), "access")
    assert isinstance(claims[SESSION_CLAIM], str)
    assert (await harness.client.get("/api/auth/me", headers=admin)).status_code == 200

    assert (await harness.client.post("/api/auth/logout")).status_code == 204

    assert (await harness.client.get("/api/auth/me", headers=admin)).status_code == 401
    assert (await harness.client.get("/api/auth/me", headers=practice.admin)).status_code == 200


async def test_an_access_token_stops_once_its_session_moves_to_another_practice(harness):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)

    moved = await switch(harness, sam, both.riverbend.id)

    assert moved.status_code == 200, moved.text
    assert (await harness.client.get("/api/notes", headers=sam.headers)).status_code == 401
    assert (await harness.client.get("/api/notes", headers=bearer(moved.json()))).status_code == 200
