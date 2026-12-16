from datetime import timedelta

from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import UserToken, utcnow
from app.services.attention import EXPIRED_INVITES, practice_attention
from app.services.memberships import NO_INVITATION
from app.services.team import NOT_JOINED, REMOVE_INVITATION
from tests.api.membership_helpers import (
    RIVERBEND_ADMIN,
    SAM,
    access_log,
    bearer,
    invited_by_riverbend,
    me,
    membership_of,
    signed_in,
    switch,
)
from tests.api.organization_helpers import organization_of_two, organization_path
from tests.api.provider_account_helpers import invite_to_sign_in, second_provider, sign_in_path, sign_in_status
from tests.builders import (
    PASSWORD,
    back_from_google,
    invite_member,
    practice_with_member,
    practice_with_provider,
    reviewed_note,
)

LEE = "lee@harbor.example.com"
PRACTICE_ROUTES = ("/api/today", "/api/team", "/api/plan", "/api/notes", "/api/auth/preferences")
ACCOUNT_ROUTES = ("/api/auth/sessions", "/api/auth/recovery-codes", "/api/auth/appearance")


async def _invitations(harness, headers: dict[str, str]) -> list[dict]:
    listed = await harness.client.get("/api/auth/invitations", headers=headers)
    assert listed.status_code == 200, listed.text
    return listed.json()["invitations"]


async def _team_row(harness, admin: dict[str, str], email: str) -> dict:
    members = (await harness.client.get("/api/team", headers=admin)).json()["members"]
    return next(member for member in members if member["email"] == email)


def _offer(practice_id: str, name: str, role: str = "coder") -> dict[str, str]:
    return {"practice_id": practice_id, "practice_name": name, "role": role}


async def test_a_practice_adding_an_existing_account_waits_for_the_person_to_accept(harness):
    both = await invited_by_riverbend(harness)
    riverbend_admin = both.riverbend.admin
    pending = await _team_row(harness, riverbend_admin, SAM)
    assert (pending["name"], pending["status"], pending["mfa_enabled"], pending["last_active_at"]) == (
        "Samuel",
        "invited",
        None,
        None,
    )
    sam = await signed_in(harness, SAM)
    signed = await me(harness, sam.headers)
    assert (signed["practice"]["name"], [choice["name"] for choice in signed["practices"]]) == (
        "Lakeside",
        ["Lakeside"],
    )
    assert await _invitations(harness, sam.headers) == [_offer(both.riverbend.id, "Riverbend")]
    assert (await switch(harness, sam, both.riverbend.id)).status_code == 403

    accepted = await harness.client.post(f"/api/auth/invitations/{both.riverbend.id}/accept", headers=sam.headers)

    assert accepted.status_code == 200, accepted.text
    assert (accepted.json()["user"]["practice"]["name"], accepted.json()["user"]["name"]) == ("Riverbend", "Sam Patel")
    joined = await _team_row(harness, riverbend_admin, SAM)
    assert (joined["name"], joined["status"], joined["mfa_enabled"]) == ("Sam Patel", "active", False)
    assert await _invitations(harness, bearer(accepted.json())) == []


async def test_a_declined_invitation_ends_and_the_practice_learns_only_the_name_it_typed(harness):
    both = await invited_by_riverbend(harness)
    sam = await signed_in(harness, SAM)
    left = await harness.client.post(f"/api/auth/practices/{both.riverbend.id}/leave", headers=sam.headers)
    assert left.status_code == 404

    declined = await harness.client.post(f"/api/auth/invitations/{both.riverbend.id}/decline", headers=sam.headers)

    assert declined.status_code == 204
    assert await _invitations(harness, sam.headers) == []
    assert (await membership_of(both.sam_id, both.riverbend.id)).ended_at is not None
    again = await harness.client.post(f"/api/auth/invitations/{both.riverbend.id}/decline", headers=sam.headers)
    assert (again.status_code, again.json()["message"]) == (404, NO_INVITATION)
    log = await access_log(harness, both.riverbend.admin)
    rows = [(row["actor"], row["action"], row["detail"], row["ip"], row["user_agent"]) for row in log]
    assert ("Bodha", "invite declined", "Samuel, Coder", None, None) in rows
    assert not any("Sam Patel" in f"{row['actor']} {row['detail']}" for row in log)


async def test_an_invite_link_joins_only_its_own_practice_and_signs_in_there(harness):
    lakeside = await practice_with_provider(harness)
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email=RIVERBEND_ADMIN)
    for practice, name in ((lakeside, "Lee Park"), (riverbend, "Lee P.")):
        body = {"name": name, "email": LEE, "role": "coder"}
        assert (await harness.client.post("/api/team", headers=practice.admin, json=body)).status_code == 200
    to, body = harness.messenger.sent[-1]
    assert to == LEE and body.startswith("Lee P., you have been invited")
    token = harness.messenger.last_fragment()

    joined = await harness.client.post("/api/auth/password", json={"token": token, "password": PASSWORD})

    assert joined.status_code == 200, joined.text
    user = joined.json()["user"]
    assert (user["practice"]["name"], user["name"]) == ("Riverbend", "Lee P.")
    assert [choice["name"] for choice in user["practices"]] == ["Riverbend"]
    assert await _invitations(harness, bearer(joined.json())) == [_offer(lakeside.id, "Lakeside")]
    waiting = await _team_row(harness, lakeside.admin, LEE)
    assert (waiting["name"], waiting["status"], waiting["mfa_enabled"]) == ("Lee Park", "invited", None)


async def test_a_person_with_only_invitations_reaches_their_account_and_nothing_else(harness):
    practice = await practice_with_provider(harness)
    body = {"name": "Lee Park", "email": LEE, "role": "coder"}
    assert (await harness.client.post("/api/team", headers=practice.admin, json=body)).status_code == 200
    harness.google.returns("code-1", subject="google-lee", email=LEE)
    await back_from_google(harness, "code-1")

    session = (await harness.client.post("/api/auth/refresh")).json()

    headers = bearer(session)
    assert (session["user"]["role"], session["user"]["practice"], session["user"]["practices"]) == ("invitee", None, [])
    assert session["user"]["name"] == "Lee Park"
    for path in PRACTICE_ROUTES:
        assert (await harness.client.get(path, headers=headers)).status_code == 403, path
    for path in ACCOUNT_ROUTES:
        assert (await harness.client.get(path, headers=headers)).status_code == 200, path
    assert await _invitations(harness, headers) == [_offer(practice.id, "Lakeside")]


async def test_before_joining_an_invitation_can_be_resent_or_removed_but_not_blocked_or_reset(harness):
    both = await invited_by_riverbend(harness)
    riverbend_admin = both.riverbend.admin
    person = f"/api/team/{both.sam_id}"

    blocked = await harness.client.patch(person, headers=riverbend_admin, json={"blocked": True})
    resets = [
        await harness.client.post(f"{person}/{step}", headers=riverbend_admin)
        for step in ("reset-mfa", "reset-password")
    ]
    resent = await harness.client.post(f"{person}/resend-invite", headers=riverbend_admin)

    assert (blocked.status_code, blocked.json()["message"]) == (409, REMOVE_INVITATION)
    assert [(reset.status_code, reset.json()["message"]) for reset in resets] == [(409, NOT_JOINED)] * 2
    assert resent.status_code == 204
    to, body = harness.messenger.sent[-1]
    assert to == SAM and "/account#invitations" in body and "/set-password" not in body
    assert (await harness.client.delete(person, headers=riverbend_admin)).status_code == 204
    sam = await signed_in(harness, SAM)
    assert await _invitations(harness, sam.headers) == []


async def test_a_practice_sees_sign_in_events_only_of_people_who_joined_it(harness):
    both = await invited_by_riverbend(harness)

    wrong = await harness.client.post("/api/auth/login", json={"email": SAM, "password": "not-the-password"})

    assert wrong.status_code == 401
    assert [row for row in await access_log(harness, both.riverbend.admin) if row["actor"] == "Sam Patel"] == []
    lakeside = [row["action"] for row in await access_log(harness, both.lakeside.admin) if row["actor"] == "Sam Patel"]
    assert "sign-in failed" in lakeside


async def test_an_invitation_elsewhere_leaves_a_practice_free_to_reset_its_members_two_step(harness):
    both = await invited_by_riverbend(harness)

    reset = await harness.client.post(f"/api/team/{both.sam_id}/reset-mfa", headers=both.lakeside.admin)

    assert reset.status_code == 204


async def test_a_used_link_never_marks_a_later_invitation_as_expired(harness):
    both = await invited_by_riverbend(harness)
    lapsed = utcnow() - timedelta(hours=1)
    async with SessionFactory() as db:
        await db.execute(
            update(UserToken).where(UserToken.user_id == both.sam_id).values(expires_at=lapsed, practice_id=None)
        )
        await db.commit()

        counted = await practice_attention(db, both.riverbend.id, now=utcnow())

    assert counted[EXPIRED_INVITES] == 0


async def test_a_note_cannot_be_assigned_to_someone_who_has_not_joined(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email=RIVERBEND_ADMIN)
    sam_id = await invite_member(harness, riverbend, name="Sam Patel", email=SAM, role="coder")
    body = {"name": "Samuel", "email": SAM, "role": "coder"}
    assert (await harness.client.post("/api/team", headers=practice.admin, json=body)).json()["id"] == sam_id

    refused = await harness.client.post(
        "/api/notes/assign", headers=practice.admin, json={"note_ids": [note_id], "user_id": sam_id}
    )

    assert (refused.status_code, refused.json()["message"]) == (404, "person not found")


async def test_a_provider_sign_in_for_an_existing_account_waits_for_acceptance(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email=RIVERBEND_ADMIN)
    sharing = await second_provider(harness, riverbend, email=SAM)
    assert (await invite_to_sign_in(harness, sharing)).status_code == 204
    to, body = harness.messenger.sent[-1]
    assert to == SAM and "Riverbend invited you" in body and "/set-password" not in body
    assert await sign_in_status(harness, riverbend) == {"Amara Okafor": "invited", "Elena Varga": None}
    refused = await harness.client.post(sign_in_path(sharing.provider_id, "/reset-two-step"), headers=riverbend.admin)
    assert (refused.status_code, refused.json()["message"]) == (409, NOT_JOINED)
    sam = await signed_in(harness, SAM)

    accepted = await harness.client.post(f"/api/auth/invitations/{riverbend.id}/accept", headers=sam.headers)

    assert (accepted.status_code, accepted.json()["mfa"]) == (200, "setup")
    assert await sign_in_status(harness, riverbend) == {"Amara Okafor": "active", "Elena Varga": None}


async def test_an_organization_adding_an_existing_account_leaves_an_invitation_in_each_practice(harness):
    group = await organization_of_two(harness)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    await invite_member(harness, harbor, name="Sam Patel", email=SAM, role="coder")
    places = [
        {"practice_id": group.lakeside.id, "role": "coder"},
        {"practice_id": group.riverbend.id, "role": "viewer"},
    ]
    body = {"name": "Samuel", "email": SAM, "practices": places}

    added = await harness.client.post(organization_path(group, "/people"), headers=group.lakeside.admin, json=body)

    assert added.status_code == 200, added.text
    to, mail = harness.messenger.sent[-1]
    assert to == SAM and "/account#invitations" in mail and "/set-password" not in mail
    sam = await signed_in(harness, SAM)
    assert (await me(harness, sam.headers))["practice"]["name"] == "Harbor"
    offered = sorted(await _invitations(harness, sam.headers), key=lambda offer: offer["practice_name"])
    assert offered == [_offer(group.lakeside.id, "Lakeside"), _offer(group.riverbend.id, "Riverbend", "viewer")]
