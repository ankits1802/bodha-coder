from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Practice
from tests.api.organization_helpers import Group, organization_of_two, organization_path
from tests.builders import PASSWORD, invite_member, sign_in

NEW_ADMIN = "casey@acme.example.com"
OFFICE = "dana@lakeside.example.com"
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
    headers = await sign_in(harness.client, NEW_ADMIN)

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
    again = await harness.client.post("/api/auth/login", json={"email": NEW_ADMIN, "password": PASSWORD})
    assert again.status_code == 401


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
