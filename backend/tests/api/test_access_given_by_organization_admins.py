from tests.api.membership_helpers import access_log, bearer, me, membership_of, signed_in, switch
from tests.api.organization_helpers import (
    GROUP_NAME,
    ORG_ADMIN,
    RIVERBEND_ADMIN,
    Group,
    organization_of_two,
    organization_path,
)
from tests.drive_fakes import CODE, REFRESH_TOKEN, set_up_drive


async def _holding_access(harness, group: Group, *, role: str = "coder") -> tuple[str, dict[str, str]]:
    person = await signed_in(harness, ORG_ADMIN, group.lakeside.secrets)
    path = organization_path(group, f"/practices/{group.riverbend.id}/access")
    granted = await harness.client.post(path, headers=person.headers, json={"role": role, "reason": "Cover"})
    assert granted.status_code == 204, granted.text
    switched = await switch(harness, person, group.riverbend.id)
    assert switched.status_code == 200, switched.text
    headers = bearer(switched.json())
    return (await me(harness, headers))["id"], headers


async def _remove(harness, group: Group, admin_id: str) -> None:
    removed = await harness.client.delete(f"/api/hq/organizations/{group.id}/admins/{admin_id}", headers=group.hq)
    assert removed.status_code == 204, removed.text


async def _logged(harness, admin: dict[str, str], action: str) -> list[str]:
    return [entry["detail"] for entry in await access_log(harness, admin) if entry["action"] == action]


async def test_removing_an_organization_admin_ends_the_access_they_gave_themselves(harness):
    group = await organization_of_two(harness)
    admin_id, in_riverbend = await _holding_access(harness, group)

    await _remove(harness, group, admin_id)

    assert (await membership_of(admin_id, group.riverbend.id)).ended_at is not None
    assert (await membership_of(admin_id, group.lakeside.id)).ended_at is None
    assert (await harness.client.get("/api/notes", headers=in_riverbend)).status_code in (401, 403)
    [detail] = await _logged(harness, group.riverbend.admin, "access of organization admin ended")
    assert detail.endswith(f" as Coder, {GROUP_NAME}")
    to, body = harness.messenger.sent[-1]
    assert to == RIVERBEND_ADMIN
    assert body.endswith("the access they gave themselves to Riverbend on Bodha Assure has ended.")


async def test_a_drive_connection_made_with_that_access_ends_at_google_too(harness, monkeypatch):
    drive = set_up_drive(monkeypatch)
    group = await organization_of_two(harness)
    admin_id, in_riverbend = await _holding_access(harness, group)
    connected = await harness.client.post("/api/drive/connection", headers=in_riverbend, json={"code": CODE})
    assert connected.status_code == 200, connected.text

    await _remove(harness, group, admin_id)

    assert drive.revoked == [REFRESH_TOKEN]


async def test_closing_a_practice_ends_its_drive_connections_at_google(harness, monkeypatch):
    drive = set_up_drive(monkeypatch)
    group = await organization_of_two(harness)
    connected = await harness.client.post("/api/drive/connection", headers=group.riverbend.admin, json={"code": CODE})
    assert connected.status_code == 200, connected.text
    path = f"/api/hq/practices/{group.riverbend.id}"
    await harness.client.patch(path, headers=group.hq, json={"status": "ended"})

    closed = await harness.client.post(f"{path}/close", headers=group.hq, json={"confirm_name": "Riverbend"})

    assert closed.status_code == 204, closed.text
    assert drive.revoked == [REFRESH_TOKEN]


async def _added_practice(harness, group: Group) -> tuple[str, str, dict[str, str]]:
    person = await signed_in(harness, ORG_ADMIN, group.lakeside.secrets)
    body = {"name": "Bayside", "time_zone": "America/Chicago", "agreed": True}
    added = await harness.client.post(organization_path(group, "/practices"), headers=person.headers, json=body)
    assert added.status_code == 200, added.text
    switched = await switch(harness, person, added.json()["id"])
    headers = bearer(switched.json())
    return (await me(harness, headers))["id"], added.json()["id"], headers


async def test_the_only_admin_of_a_practice_they_added_stays_and_the_practice_log_says_so(harness):
    group = await organization_of_two(harness)
    admin_id, practice_id, headers = await _added_practice(harness, group)

    await _remove(harness, group, admin_id)

    assert (await membership_of(admin_id, practice_id)).ended_at is None
    [detail] = await _logged(harness, headers, "access of former organization admin kept")
    assert detail.endswith("the only admin of the practice")


async def test_a_practice_leaving_the_organization_is_told_which_organization_admins_keep_access(harness):
    group = await organization_of_two(harness)
    admin_id, _ = await _holding_access(harness, group)

    path = f"/api/hq/organizations/{group.id}/practices/{group.riverbend.id}"
    assert (await harness.client.delete(path, headers=group.hq)).status_code == 204

    assert (await membership_of(admin_id, group.riverbend.id)).ended_at is None
    [detail] = await _logged(harness, group.riverbend.admin, "practice left organization")
    assert detail.startswith(f"{GROUP_NAME}; organization admins who keep access: ")
    assert detail.endswith(" as Coder")


async def test_security_changes_are_in_the_practices_own_access_log(harness):
    group = await organization_of_two(harness)
    body = {"mfa_roles": ["admin"], "idle_minutes": 30, "access_log_years": 8}
    saved = await harness.client.put("/api/practice/security", headers=group.riverbend.admin, json=body)
    assert saved.status_code == 204, saved.text

    details = await _logged(harness, group.riverbend.admin, "security changed")

    assert details == ["two-step: admin; sign-out 30 min; access log kept 8 years"]
