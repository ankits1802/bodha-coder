from __future__ import annotations

from tests.api.organization_helpers import Group, organization_of_two, organization_path
from tests.api.sso_helpers import connection_for, save_settings, settings_body, sso_ready
from tests.builders import accept_invite, invite_member, practice_with_provider, sign_in

SECOND = "second@lakeside.example.com"
ACME = "acme.example.com"
KIM, LOU = "kim@acme.example.com", "lou@harbor.example.com"


async def _id(harness, headers) -> str:
    return (await harness.client.get("/api/auth/me", headers=headers)).json()["id"]


async def _statuses(harness, *people) -> list[int]:
    return [(await harness.client.get("/api/auth/me", headers=headers)).status_code for headers in people]


async def _organization_requires_sso(harness, group: Group, idp) -> None:
    admin = group.lakeside.admin
    domains = organization_path(group, "/domains")
    body = {"domain": ACME, "practice_id": group.lakeside.id}
    claim_id = (await harness.client.post(domains, headers=admin, json=body)).json()["id"]
    listed = (await harness.client.get(domains, headers=admin)).json()
    harness.dns.records[ACME] = [next(row["txt_record"] for row in listed if row["id"] == claim_id)]
    assert (await harness.client.post(f"{domains}/{claim_id}/check", headers=admin)).status_code == 204
    path = organization_path(group, "/sso")
    await connection_for(harness, admin, path)
    required = settings_body((idp,), claim_ids=[claim_id], required=True, break_glass=[await _id(harness, admin)])
    saved = await save_settings(harness, admin, required, path)
    assert saved.status_code == 200, saved.text


async def test_an_admin_taken_off_break_glass_is_signed_out_of_the_practices_that_need_single_sign_on(harness, idp):
    practice = await practice_with_provider(harness)
    person = {"name": "Second Admin", "email": SECOND, "role": "admin"}
    assert (await harness.client.post("/api/team", headers=practice.admin, json=person)).status_code == 200
    await accept_invite(harness)
    second = await sign_in(harness.client, SECOND, secret_box={})
    setup = await sso_ready(harness, practice, idp)
    keeper, other = await _id(harness, practice.admin), await _id(harness, second)

    def required(break_glass: list[str]) -> dict:
        return settings_body((idp,), claim_ids=[setup.claim_id], required=True, break_glass=break_glass)

    assert (await save_settings(harness, practice.admin, required([keeper, other]))).status_code == 200
    kept = await _statuses(harness, second, practice.admin)
    assert (await save_settings(harness, practice.admin, required([keeper]))).status_code == 200

    assert kept == [200, 200]
    assert await _statuses(harness, second, practice.admin) == [401, 200]


async def test_joining_an_organization_that_needs_single_sign_on_ends_the_own_sign_ins_it_covers(harness, idp):
    group = await organization_of_two(harness)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    await invite_member(harness, harbor, name="Kim Lowe", email=KIM, role="coder")
    await invite_member(harness, harbor, name="Lou Hart", email=LOU, role="coder")
    kim, lou = [await sign_in(harness.client, email) for email in (KIM, LOU)]
    await _organization_requires_sso(harness, group, idp)
    before = await _statuses(harness, kim, lou, harbor.admin)

    attached = await harness.client.post(
        f"/api/hq/organizations/{group.id}/practices", headers=group.hq, json={"practice_id": harbor.id}
    )

    assert attached.status_code == 204, attached.text
    assert before == [200, 200, 200]
    assert await _statuses(harness, kim, lou, harbor.admin) == [401, 200, 200]
