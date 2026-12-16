from tests.api.organization_helpers import Group, organization_of_two, organization_path
from tests.builders import PASSWORD, invite_member, sign_in

OFFICE = "dana@lakeside.example.com"


async def appoint(harness, group: Group) -> None:
    added = await harness.client.post(
        f"/api/hq/organizations/{group.id}/admins",
        headers=group.hq,
        json={"name": "Dana Ruiz", "email": OFFICE, "reason": "Billing office"},
    )
    assert added.status_code == 200, added.text


async def test_an_organization_admin_who_works_in_a_role_without_two_step_is_asked_for_it_at_sign_in(harness):
    group = await organization_of_two(harness)
    await invite_member(harness, group.lakeside, name="Dana Ruiz", email=OFFICE, role="viewer")
    await appoint(harness, group)

    signed_in = await harness.client.post("/api/auth/login", json={"email": OFFICE, "password": PASSWORD})

    assert (signed_in.status_code, signed_in.json().get("mfa")) == (200, "setup")


async def test_a_session_without_two_step_is_not_renewed_once_its_person_becomes_an_organization_admin(harness):
    group = await organization_of_two(harness)
    await invite_member(harness, group.lakeside, name="Dana Ruiz", email=OFFICE, role="viewer")
    await sign_in(harness.client, OFFICE)
    assert (await harness.client.post("/api/auth/refresh")).status_code == 200
    await appoint(harness, group)

    refreshed = await harness.client.post("/api/auth/refresh")

    assert (refreshed.status_code, refreshed.json()["message"]) == (401, "sign in again")


async def test_organization_pages_need_a_session_that_passed_two_step(harness):
    group = await organization_of_two(harness)
    await invite_member(harness, group.lakeside, name="Dana Ruiz", email=OFFICE, role="viewer")
    dana = await sign_in(harness.client, OFFICE)
    await appoint(harness, group)

    for path in (organization_path(group), organization_path(group, "/plan")):
        opened = await harness.client.get(path, headers=dana)
        assert (opened.status_code, opened.json()["message"]) == (401, "sign in again with two-step verification")
