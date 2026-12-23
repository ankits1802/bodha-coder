from urllib.parse import parse_qs, urlsplit

from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Session
from app.services import sso_settings
from tests.api.membership_helpers import (
    REFRESH,
    SAM,
    Person,
    invited_by_riverbend,
    membership_of,
    signed_in,
    switch,
    two_practices,
)
from tests.api.organization_helpers import organization_of_two, organization_path, verified_domain
from tests.api.sso_helpers import (
    PRACTICE_SSO,
    connection_for,
    person,
    refused_location,
    save_settings,
    sessions_of,
    settings_body,
    sign_in_location,
    sso_ready,
    sso_round_trip,
)
from tests.builders import PASSWORD, back_from, invite_member, pass_two_step, practice_with_provider

SAM_FACTS = {"email": SAM, "name": "Sam Patel"}


async def _admin_id(harness, practice) -> str:
    return (await harness.client.get("/api/auth/me", headers=practice.admin)).json()["id"]


async def _require(harness, practice, idp, claim_id: str) -> None:
    keeper = await _admin_id(harness, practice)
    body = settings_body((idp,), claim_ids=[claim_id], required=True, break_glass=[keeper])
    saved = await save_settings(harness, practice.admin, body)
    assert saved.status_code == 200, saved.text


async def _through_sso(harness, connection_id: str, idp) -> Person:
    back = await sso_round_trip(harness, connection_id, idp, **SAM_FACTS)
    assert back.headers["location"] == sign_in_location("signed_in")
    refreshed = await harness.client.post("/api/auth/refresh")
    assert refreshed.status_code == 200, refreshed.text
    headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    return Person(headers, harness.client.cookies.get("bodha_refresh", **REFRESH))


async def _practice_id(harness, headers) -> str:
    return (await harness.client.get("/api/auth/me", headers=headers)).json()["practice"]["id"]


async def test_single_sign_on_lands_in_a_practice_that_owns_it_even_when_another_was_used_last(harness, idp):
    both = await two_practices(harness)
    own = await signed_in(harness, SAM)
    assert (await switch(harness, own, both.riverbend.id)).status_code == 200
    setup = await sso_ready(harness, both.lakeside, idp)

    sam = await _through_sso(harness, setup.connection_id, idp)

    assert await _practice_id(harness, sam.headers) == both.lakeside.id
    assert (await sessions_of(both.sam_id))[-1].sso_connection_id == setup.connection_id


async def test_a_single_sign_on_session_does_not_switch_to_a_practice_outside_it(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    sam = await _through_sso(harness, setup.connection_id, idp)

    refused = await switch(harness, sam, both.riverbend.id)

    assert (refused.status_code, refused.json()["error"]) == (403, "own_sign_in_required")
    assert await _practice_id(harness, sam.headers) == both.lakeside.id


async def test_a_single_sign_on_session_does_not_accept_an_invitation_from_outside_it(harness, idp):
    both = await invited_by_riverbend(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    sam = await _through_sso(harness, setup.connection_id, idp)

    refused = await harness.client.post(f"/api/auth/invitations/{both.riverbend.id}/accept", headers=sam.headers)

    assert (refused.status_code, refused.json()["error"]) == (403, "own_sign_in_required")
    assert (await membership_of(both.sam_id, both.riverbend.id)).status == "invited"


async def test_a_person_with_no_place_at_the_owner_is_not_signed_in(harness, idp):
    lakeside = await practice_with_provider(harness)
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email="admin@riverbend.example.com")
    await invite_member(harness, riverbend, name="Sam Patel", email=SAM, role="coder")
    setup = await sso_ready(harness, lakeside, idp)

    back = await sso_round_trip(harness, setup.connection_id, idp, **SAM_FACTS)

    assert back.headers["location"] == refused_location("no_practice")
    assert [row.sso_connection_id for row in await sessions_of((await person(SAM)).id)].count(setup.connection_id) == 0


async def test_the_two_step_check_keeps_the_limit_of_the_sign_in_it_completes(harness, idp):
    both = await two_practices(harness, riverbend_role="compliance")
    challenge = (await switch(harness, await signed_in(harness, SAM), both.riverbend.id)).json()
    begun = await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": challenge["mfa_token"]})
    secret = begun.json()["secret"]
    await pass_two_step(harness.client, SAM, challenge["mfa_token"], secret)
    setup = await sso_ready(harness, both.lakeside, idp)

    back = await sso_round_trip(harness, setup.connection_id, idp, **SAM_FACTS)
    [token] = parse_qs(urlsplit(back.headers["location"]).fragment)["mfa"]
    passed = await pass_two_step(harness.client, SAM, token, secret)
    headers = {"Authorization": f"Bearer {passed['access_token']}"}
    sam = Person(headers, harness.client.cookies.get("bodha_refresh", **REFRESH))

    assert await _practice_id(harness, headers) == both.lakeside.id
    assert (await switch(harness, sam, both.riverbend.id)).json()["error"] == "own_sign_in_required"


async def test_a_session_ends_at_its_next_renewal_once_single_sign_on_is_removed(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    await _through_sso(harness, setup.connection_id, idp)

    assert (await harness.client.delete(PRACTICE_SSO, headers=both.lakeside.admin)).status_code == 200

    assert (await harness.client.post("/api/auth/refresh")).status_code == 401


async def test_required_single_sign_on_leaves_a_password_for_the_other_practice_only(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    await _require(harness, both.lakeside, idp, setup.claim_id)

    sam = await signed_in(harness, SAM)
    refused = await switch(harness, sam, both.lakeside.id)
    wrong = await harness.client.post("/api/auth/login", json={"email": SAM, "password": PASSWORD + "x"})

    assert await _practice_id(harness, sam.headers) == both.riverbend.id
    assert (refused.status_code, refused.json()["error"]) == (403, "sso_required")
    assert (wrong.status_code, wrong.json()["error"]) == (403, "sso_required")


async def test_required_single_sign_on_leaves_google_for_the_other_practice_only(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    await _require(harness, both.lakeside, idp, setup.claim_id)
    harness.providers["google"].returns("code-1", subject="g-sam", email=SAM, name="Sam Patel")

    await back_from(harness, "google", "code-1")
    refreshed = await harness.client.post("/api/auth/refresh")

    assert refreshed.status_code == 200, refreshed.text
    headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    assert await _practice_id(harness, headers) == both.riverbend.id


async def test_single_sign_on_of_a_practice_does_not_open_the_organization_around_it(harness, idp):
    group = await organization_of_two(harness)
    setup = await sso_ready(harness, group.lakeside, idp)
    me = (await harness.client.get("/api/auth/me", headers=group.lakeside.admin)).json()
    opened = await harness.client.get(organization_path(group, ""), headers=group.lakeside.admin)

    back = await sso_round_trip(harness, setup.connection_id, idp, email=me["email"], name=me["name"])
    [token] = parse_qs(urlsplit(back.headers["location"]).fragment)["mfa"]
    passed = await pass_two_step(harness.client, me["email"], token, group.lakeside.secrets[me["email"]])
    headers = {"Authorization": f"Bearer {passed['access_token']}"}
    refused = await harness.client.get(organization_path(group, ""), headers=headers)

    assert opened.status_code == 200
    assert (refused.status_code, refused.json()["error"]) == (403, "own_sign_in_required")


async def test_single_sign_on_takes_only_domains_verified_by_dns(harness, idp, monkeypatch):
    practice = await practice_with_provider(harness)
    claim_id = await verified_domain(harness, practice.admin, mode="off")
    await connection_for(harness, practice.admin)
    listed = sso_settings.claims_in

    async def by_email(db, scope):
        return [{**row, "verified_via": "email"} for row in await listed(db, scope)]

    monkeypatch.setattr(sso_settings, "claims_in", by_email)
    refused = await save_settings(harness, practice.admin, settings_body((idp,), claim_ids=[claim_id]))

    assert refused.status_code == 422
    assert "DNS record" in refused.json()["message"]


async def test_a_single_sign_on_session_does_not_leave_or_decline_a_practice_outside_it(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    sam = await _through_sso(harness, setup.connection_id, idp)

    left = await harness.client.post(f"/api/auth/practices/{both.riverbend.id}/leave", headers=sam.headers)
    declined = await harness.client.post(f"/api/auth/invitations/{both.riverbend.id}/decline", headers=sam.headers)
    own = await harness.client.post(f"/api/auth/practices/{both.lakeside.id}/leave", headers=sam.headers)

    assert [answer.status_code for answer in (left, declined, own)] == [403, 403, 204]
    assert left.json()["error"] == declined.json()["error"] == "own_sign_in_required"
    assert (await membership_of(both.sam_id, both.riverbend.id)).ended_at is None


async def test_a_single_sign_on_session_lists_and_signs_out_only_the_devices_in_its_owners_practices(harness, idp):
    both = await two_practices(harness)
    setup = await sso_ready(harness, both.lakeside, idp)
    assert (await switch(harness, await signed_in(harness, SAM), both.riverbend.id)).status_code == 200
    await signed_in(harness, SAM)
    async with SessionFactory() as db:
        lakeside = await db.scalar(
            update(Session)
            .where(Session.id == (await sessions_of(both.sam_id))[-1].id)
            .values(practice_id=both.lakeside.id)
            .returning(Session.id)
        )
        await db.commit()
    [riverbend] = [row.id for row in await sessions_of(both.sam_id) if row.practice_id == both.riverbend.id]
    sam = await _through_sso(harness, setup.connection_id, idp)

    listed = (await harness.client.get("/api/auth/sessions", headers=sam.headers)).json()
    refused = await harness.client.delete(f"/api/auth/sessions/{riverbend}", headers=sam.headers)
    others = await harness.client.post("/api/auth/sessions/end-others", headers=sam.headers)

    assert lakeside in {device["id"] for device in listed}
    assert riverbend not in {device["id"] for device in listed}
    assert (refused.status_code, refused.json()["error"], others.status_code) == (403, "own_sign_in_required", 204)
    left = {row.id for row in await sessions_of(both.sam_id) if row.revoked_at is None}
    current = next(device["id"] for device in listed if device["current"])
    assert left == {riverbend, current}


async def _setup_token(harness, connection_id: str, idp) -> str:
    back = await sso_round_trip(harness, connection_id, idp, **SAM_FACTS)
    fragment = parse_qs(urlsplit(back.headers["location"]).fragment)
    assert fragment["setup"] == ["1"]
    return fragment["mfa"][0]


async def test_someone_who_also_works_elsewhere_sets_up_two_step_from_their_own_sign_in(harness, idp):
    both = await two_practices(harness, riverbend_role="compliance")
    setup = await sso_ready(harness, both.riverbend, idp)
    await _require(harness, both.riverbend, idp, setup.claim_id)
    token = await _setup_token(harness, setup.connection_id, idp)

    refused = await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": token})
    unverified = await harness.client.post("/api/auth/mfa/verify", json={"mfa_token": token, "code": "000000"})
    own = await signed_in(harness, SAM, secrets := {})
    back = await sso_round_trip(harness, setup.connection_id, idp, **SAM_FACTS)

    assert [(answer.status_code, answer.json()["error"]) for answer in (refused, unverified)] == [
        (403, "own_sign_in_required")
    ] * 2
    assert SAM in secrets
    assert await _practice_id(harness, own.headers) == both.lakeside.id
    assert parse_qs(urlsplit(back.headers["location"]).fragment)["setup"] == ["0"]


async def test_someone_who_works_only_at_the_owner_sets_up_two_step_after_single_sign_on(harness, idp):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Sam Patel", email=SAM, role="compliance")
    setup = await sso_ready(harness, practice, idp)
    token = await _setup_token(harness, setup.connection_id, idp)

    assert (await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": token})).status_code == 200
