from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Practice
from app.services.team import IN_AN_ORGANIZATION
from tests.api.organization_helpers import Group, organization_of_two, organization_path
from tests.api.provider_account_helpers import invite_to_sign_in, second_provider, sign_in_path
from tests.builders import PASSWORD, accept_invite, invite_member, practice_with_provider, sign_in
from tests.builders import Practice as BuiltPractice

NEW_ADMIN = "casey@acme.example.com"
OFFICE = "dana@lakeside.example.com"
HARBOR_ADMIN = "admin@harbor.example.com"
PRACTICE_ROUTES = ("/api/today", "/api/team", "/api/plan", "/api/notes", "/api/auth/preferences")
ACCOUNT_ROUTES = ("/api/auth/sessions", "/api/auth/recovery-codes", "/api/auth/appearance")


async def _add_admin(group: Group, harness, *, name: str, email: str) -> str:
    added = await harness.client.post(
        f"/api/hq/organizations/{group.id}/admins",
        headers=group.hq,
        json={"name": name, "email": email, "reason": "Finance lead"},
    )
    assert added.status_code == 200, added.text
    return added.json()["id"]


async def _admin_status(group: Group, harness, email: str) -> str:
    page = (await harness.client.get(f"/api/hq/organizations/{group.id}", headers=group.hq)).json()
    return next(admin["status"] for admin in page["admins"] if admin["email"] == email)


async def test_hq_invites_a_new_person_who_then_signs_in_to_the_organization_alone(harness):
    group = await organization_of_two(harness)
    admin_id = await _add_admin(group, harness, name="Casey Fox", email=NEW_ADMIN)
    assert harness.messenger.sent[-1][0] == NEW_ADMIN
    assert "/set-password#" in harness.messenger.sent[-1][1]
    assert await _admin_status(group, harness, NEW_ADMIN) == "invited"

    token = harness.messenger.last_fragment()
    first = await harness.client.post("/api/auth/password", json={"token": token, "password": PASSWORD})
    assert (first.status_code, first.json().get("mfa")) == (200, "setup")
    secrets: dict[str, str] = {}
    headers = await sign_in(harness.client, NEW_ADMIN, secret_box=secrets)

    me = (await harness.client.get("/api/auth/me", headers=headers)).json()
    assert (me["role"], me["practice"], me["practices"], me["billing_only"]) == ("organization", None, [], False)
    assert [choice["id"] for choice in me["organizations"]] == [group.id]
    assert await _admin_status(group, harness, NEW_ADMIN) == "active"
    for path in (organization_path(group), organization_path(group, "/plan"), organization_path(group, "/insights")):
        opened = await harness.client.get(path, headers=headers)
        assert opened.status_code == 200, (path, opened.text)
    for path in ACCOUNT_ROUTES:
        assert (await harness.client.get(path, headers=headers)).status_code == 200, path
    for path in PRACTICE_ROUTES:
        assert (await harness.client.get(path, headers=headers)).status_code == 403, path

    removed = await harness.client.delete(f"/api/hq/organizations/{group.id}/admins/{admin_id}", headers=group.hq)
    assert removed.status_code == 204
    assert (await harness.client.get("/api/auth/me", headers=headers)).status_code == 401
    again = await sign_in(harness.client, NEW_ADMIN, secret_box=secrets)
    assert (await harness.client.get("/api/auth/me", headers=again)).json()["role"] == "invitee"
    assert (await harness.client.get(organization_path(group), headers=again)).status_code in (403, 404)


async def test_an_organization_admin_whose_only_practice_has_ended_still_reaches_the_organization(harness):
    group = await organization_of_two(harness)
    await invite_member(harness, group.lakeside, name="Dana Ruiz", email=OFFICE, role="viewer")
    await _add_admin(group, harness, name="Dana Ruiz", email=OFFICE)
    assert "/set-password" not in harness.messenger.sent[-1][1]
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == group.lakeside.id).values(status="ended"))
        await db.commit()

    office = await sign_in(harness.client, OFFICE)

    me = (await harness.client.get("/api/auth/me", headers=office)).json()
    assert (me["role"], me["practice"]) == ("organization", None)
    assert (await harness.client.get(organization_path(group), headers=office)).status_code == 200
    assert (await harness.client.get("/api/today", headers=office)).status_code == 403


async def test_hq_resends_an_organization_admin_invite_only_while_it_is_pending(harness):
    group = await organization_of_two(harness)
    admin_id = await _add_admin(group, harness, name="Casey Fox", email=NEW_ADMIN)
    first = harness.messenger.last_fragment()
    path = f"/api/hq/organizations/{group.id}/admins/{admin_id}/resend-invite"

    resent = await harness.client.post(path, headers=group.hq)

    assert resent.status_code == 204
    assert harness.messenger.sent[-1][0] == NEW_ADMIN
    second = harness.messenger.last_fragment()
    assert second != first
    accepted = await harness.client.post("/api/auth/password", json={"token": second, "password": PASSWORD})
    assert accepted.status_code == 200, accepted.text
    again = await harness.client.post(path, headers=group.hq)
    unknown = await harness.client.post(path.replace(admin_id, "nobody"), headers=group.hq)
    assert (again.status_code, unknown.status_code) == (409, 404)


async def _accepts(harness, email: str, practice_id: str) -> None:
    headers = await sign_in(harness.client, email, secret_box={})
    accepted = await harness.client.post(f"/api/auth/invitations/{practice_id}/accept", headers=headers)
    assert accepted.status_code == 200, accepted.text


async def _organization_admin_and_harbor(harness) -> tuple[Group, str, BuiltPractice]:
    group = await organization_of_two(harness)
    admin_id = await _add_admin(group, harness, name="Casey Fox", email=NEW_ADMIN)
    await accept_invite(harness)
    return group, admin_id, await practice_with_provider(harness, name="Harbor", admin_email=HARBOR_ADMIN)


async def test_a_practice_that_adds_an_organization_admin_cannot_turn_off_their_two_step(harness):
    group, admin_id, harbor = await _organization_admin_and_harbor(harness)
    added = await harness.client.post(
        "/api/team", headers=harbor.admin, json={"name": "Casey Fox", "email": NEW_ADMIN, "role": "viewer"}
    )
    assert added.status_code == 200, added.text
    await _accepts(harness, NEW_ADMIN, harbor.id)
    reset = f"/api/team/{added.json()['id']}/reset-mfa"

    refused = await harness.client.post(reset, headers=harbor.admin)

    assert (refused.status_code, refused.json()["message"]) == (409, IN_AN_ORGANIZATION)
    removed = await harness.client.delete(f"/api/hq/organizations/{group.id}/admins/{admin_id}", headers=group.hq)
    assert removed.status_code == 204
    assert (await harness.client.post(reset, headers=harbor.admin)).status_code == 204


async def test_a_practice_cannot_turn_off_two_step_of_an_organization_admin_who_signs_in_as_its_provider(harness):
    _, _, harbor = await _organization_admin_and_harbor(harness)
    provider = await second_provider(harness, harbor, email=NEW_ADMIN)
    assert (await invite_to_sign_in(harness, provider)).status_code == 204
    await _accepts(harness, NEW_ADMIN, harbor.id)

    refused = await harness.client.post(sign_in_path(provider.provider_id, "/reset-two-step"), headers=harbor.admin)

    assert (refused.status_code, refused.json()["message"]) == (409, IN_AN_ORGANIZATION)
