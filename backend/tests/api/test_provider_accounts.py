from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Session, User
from tests.api.billing_helpers import add_provider, practice_on_plan
from tests.api.membership_helpers import access_log, me
from tests.api.organization_helpers import ORG_ADMIN, organization_of_two, organization_path
from tests.api.provider_account_helpers import (
    VARGA,
    VARGA_BODY,
    invite_to_sign_in,
    provider_account,
    provider_memberships,
    second_provider,
    sign_in_emails,
    sign_in_path,
    sign_in_status,
)
from tests.builders import PASSWORD, accept_invite, backdate_closure, invite_member, practice_with_provider, sign_in

CODER = "sam@lakeside.example.com"
HQ = "hq-admin@lakeside.example.com"


async def test_a_practice_with_a_provider_account_can_still_be_purged(harness):
    practice = await practice_with_provider(harness)
    await provider_account(harness, practice)
    hq = await sign_in(harness.client, HQ, secret_box=practice.secrets)
    path = f"/api/hq/practices/{practice.id}"
    assert (await harness.client.patch(path, headers=hq, json={"status": "ended"})).status_code == 204
    closed = await harness.client.post(f"{path}/close", headers=hq, json={"confirm_name": "Lakeside"})
    assert closed.status_code == 204, closed.text
    await backdate_closure(practice.id, 2558)

    purged = await harness.client.post(f"{path}/purge", headers=hq, json={"confirm_name": "Lakeside"})

    assert purged.status_code == 200, purged.text
    assert await provider_memberships() == []


async def test_an_invited_provider_sets_a_password_and_signs_in_with_two_step(harness):
    practice = await practice_with_provider(harness)

    invited = await invite_to_sign_in(harness, practice)

    assert invited.status_code == 204, invited.text
    assert (harness.messenger.sent[-1][0], harness.messenger.subjects[-1]) == (VARGA, "Join Lakeside on Bodha Assure")
    assert "/set-password#" in harness.messenger.sent[-1][1]
    assert await sign_in_status(harness, practice) == {"Elena Varga": "invited"}
    await accept_invite(harness)
    login = await harness.client.post("/api/auth/login", json={"email": VARGA, "password": PASSWORD})
    assert (login.status_code, login.json()["mfa"]) == (200, "setup")
    provider = await sign_in(harness.client, VARGA, secret_box=practice.secrets)
    person = await me(harness, provider)
    assert (person["role"], person["practice"]["id"]) == ("provider", practice.id)
    assert person["practices"] == [{"id": practice.id, "name": "Lakeside", "role": "provider"}]
    assert await sign_in_status(harness, practice) == {"Elena Varga": "active"}
    [membership] = await provider_memberships()
    assert (membership.role, membership.status, membership.provider_id) == ("provider", "active", practice.provider_id)
    actions = [entry["action"] for entry in await access_log(harness, practice.admin)]
    assert "provider invited to sign in" in actions


async def test_an_invite_is_resent_only_while_pending_and_never_doubled(harness):
    practice = await practice_with_provider(harness)
    assert (await invite_to_sign_in(harness, practice)).status_code == 204

    again = await invite_to_sign_in(harness, practice)
    resent = await harness.client.post(sign_in_path(practice.provider_id, "/resend"), headers=practice.admin)

    assert (again.status_code, again.json()["message"]) == (409, "this provider already has a sign-in")
    assert resent.status_code == 204, resent.text
    assert harness.messenger.subjects[-2:] == ["Join Lakeside on Bodha Assure"] * 2
    await accept_invite(harness)
    late = await harness.client.post(sign_in_path(practice.provider_id, "/resend"), headers=practice.admin)
    assert (late.status_code, late.json()["message"]) == (409, "only pending invitations can be resent")


async def test_an_email_that_already_signs_in_to_the_practice_is_refused(harness):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Sam Patel", email=CODER, role="coder")
    sharing = await second_provider(harness, practice, email=CODER)

    refused = await invite_to_sign_in(harness, sharing)

    assert (refused.status_code, refused.json()["message"]) == (409, "this email already signs in to this practice")
    assert await sign_in_status(harness, practice) == {"Amara Okafor": None, "Elena Varga": None}


async def test_only_admins_invite_providers_and_the_team_never_holds_a_provider(harness):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Sam Patel", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER, secret_box=practice.secrets)
    assert (await harness.client.post(sign_in_path(practice.provider_id), headers=coder)).status_code == 403
    await provider_account(harness, practice)
    async with SessionFactory() as db:
        varga = await db.scalar(select(User.id).where(User.email == VARGA))

    team = (await harness.client.get("/api/team", headers=practice.admin)).json()["members"]
    changed = await harness.client.patch(f"/api/team/{varga}", headers=practice.admin, json={"role": "coder"})
    as_role = {"name": "Pat Lee", "email": "pat@lakeside.example.com", "role": "provider"}
    invited = await harness.client.post("/api/team", headers=practice.admin, json=as_role)

    assert VARGA not in [member["email"] for member in team]
    assert changed.status_code == 404
    assert invited.status_code == 403


async def test_admins_see_on_the_provider_row_a_sign_in_email_that_is_not_the_rows(harness):
    practice = await practice_with_provider(harness)
    await provider_account(harness, practice)
    await invite_member(harness, practice, name="Sam Patel", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER, secret_box=practice.secrets)
    path = f"/api/providers/{practice.provider_id}"

    recased = await harness.client.put(path, headers=practice.admin, json={**VARGA_BODY, "email": VARGA.upper()})
    unchanged = await sign_in_emails(harness, practice.admin)
    elsewhere = {**VARGA_BODY, "email": "elena@varga.example.com"}
    moved = await harness.client.put(path, headers=practice.admin, json=elsewhere)

    assert (recased.status_code, moved.status_code) == (204, 204)
    assert unchanged == {"Elena Varga": None}
    assert await sign_in_emails(harness, practice.admin) == {"Elena Varga": VARGA}
    assert await sign_in_emails(harness, coder) == {"Elena Varga": None}
    assert await sign_in_status(harness, practice) == {"Elena Varga": "active"}


async def test_provider_accounts_hold_no_seats(harness):
    practice = await practice_on_plan(harness, "per_chart", seats=2)
    provider_id = (await add_provider(harness, practice)).json()["id"]
    assert (await invite_to_sign_in(harness, practice, provider_id)).status_code == 204
    first = {"name": "Sam Patel", "email": CODER, "role": "coder"}
    second = {"name": "Pat Lee", "email": "pat@lakeside.example.com", "role": "coder"}

    seated = await harness.client.post("/api/team", headers=practice.admin, json=first)
    refused = await harness.client.post("/api/team", headers=practice.admin, json=second)

    assert seated.status_code == 200, seated.text
    assert (refused.status_code, refused.json()["message"]) == (409, "all seats are in use")
    plan = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    assert (plan["users"], plan["user_limit"]) == (2, 2)


async def test_the_trial_user_limit_ignores_provider_accounts(harness):
    practice = await practice_on_plan(harness, "trial", seats=10)
    for _ in range(2):
        provider_id = (await add_provider(harness, practice)).json()["id"]
        assert (await invite_to_sign_in(harness, practice, provider_id)).status_code == 204
    for number in range(4):
        body = {"name": f"Member {number}", "email": f"member{number}@lakeside.example.com", "role": "coder"}
        assert (await harness.client.post("/api/team", headers=practice.admin, json=body)).status_code == 200

    body = {"name": "Member 4", "email": "member4@lakeside.example.com", "role": "coder"}
    refused = await harness.client.post("/api/team", headers=practice.admin, json=body)

    assert (refused.status_code, refused.json()["message"]) == (409, "the Trial plan allows up to 5 users")


async def test_making_the_provider_inactive_ends_the_sign_in_at_once(harness):
    practice = await practice_with_provider(harness)
    provider = await provider_account(harness, practice)
    assert (await harness.client.get("/api/my-notes", headers=provider)).status_code == 200

    inactive = await harness.client.put(
        f"/api/providers/{practice.provider_id}", headers=practice.admin, json={**VARGA_BODY, "active": False}
    )

    assert inactive.status_code == 204, inactive.text
    assert (await harness.client.get("/api/my-notes", headers=provider)).status_code == 401
    [membership] = await provider_memberships()
    assert membership.ended_at is not None
    async with SessionFactory() as db:
        live = await db.scalars(
            select(Session).where(Session.user_id == membership.user_id, Session.revoked_at.is_(None))
        )
        assert live.all() == []
    assert await sign_in_status(harness, practice) == {"Elena Varga": None}
    actions = [entry["action"] for entry in await access_log(harness, practice.admin)]
    assert "provider sign-in ended" in actions


async def test_removing_the_provider_or_its_sign_in_ends_the_membership(harness):
    practice = await practice_with_provider(harness)
    provider = await provider_account(harness, practice)

    removed = await harness.client.delete(sign_in_path(practice.provider_id), headers=practice.admin)
    missing = await harness.client.delete(sign_in_path(practice.provider_id), headers=practice.admin)

    assert removed.status_code == 204, removed.text
    assert missing.status_code == 404
    assert (await harness.client.get("/api/my-notes", headers=provider)).status_code == 401
    assert (await invite_to_sign_in(harness, practice)).status_code == 204
    gone = await harness.client.delete(f"/api/providers/{practice.provider_id}", headers=practice.admin)
    assert gone.json() == {"outcome": "deactivated"}
    assert [membership.ended_at is not None for membership in await provider_memberships()] == [True]


async def test_an_organization_admin_cannot_take_the_provider_role(harness):
    group = await organization_of_two(harness)
    admin = await sign_in(harness.client, ORG_ADMIN, secret_box=group.lakeside.secrets)
    reason = "Covering month-end coding"

    access = await harness.client.post(
        organization_path(group, f"/practices/{group.riverbend.id}/access"),
        headers=admin,
        json={"role": "provider", "reason": reason},
    )
    people = await harness.client.post(
        organization_path(group, "/people"),
        headers=admin,
        json={
            "name": "Pat Lee",
            "email": "pat@acme.example.com",
            "practices": [{"practice_id": group.riverbend.id, "role": "provider"}],
        },
    )

    assert (access.status_code, people.status_code) == (422, 422)
