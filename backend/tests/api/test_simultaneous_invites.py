import asyncio

from httpx import Response
from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import OrganizationMembership, PracticeMembership, SigningEvent, User
from app.services.organization_people import ALREADY_THERE
from app.services.provider_accounts import TEAM_EMAIL
from app.services.signup_join import HAS_ACCOUNT
from app.services.team import ALREADY_MEMBER, EMAIL_TAKEN
from tests.api.organization_helpers import join_token, organization_of_two, organization_path, verified_domain
from tests.api.provider_account_helpers import VARGA, invite_to_sign_in, second_provider
from tests.api.sso_helpers import assertion_for, post_back, sign_in_location, sso_ready, start
from tests.api.test_hq_admins import appoint, hq_of
from tests.api.test_hq_team import first_hq
from tests.api.test_hq_team import invite as invite_hq
from tests.api.test_identity_signup import FORM, arrive_at_sign_up
from tests.api.test_self_signup import signup_body
from tests.builders import practice_with_provider
from tests.saml_idp import encoded, signed_response

NEWCOMER = "lee@lakeside.example.com"
OTHER_NEWCOMER = "sam@lakeside.example.com"


async def _accounts(email: str) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count()).select_from(User).where(User.email == email)) or 0


async def _memberships(email: str) -> int:
    async with SessionFactory() as db:
        query = select(func.count()).select_from(PracticeMembership).join(User, User.id == PracticeMembership.user_id)
        return await db.scalar(query.where(User.email == email)) or 0


async def _agreements() -> int:
    async with SessionFactory() as db:
        query = select(func.count()).select_from(SigningEvent).where(SigningEvent.event == "agreement")
        return await db.scalar(query) or 0


def _statuses(replies: list[Response]) -> list[int]:
    return sorted(reply.status_code for reply in replies)


def _refusal(replies: list[Response]) -> str:
    return next(reply.json()["message"] for reply in replies if reply.status_code == 409)


def _team_invite(harness, practice, role: str = "coder"):
    body = {"name": "Lee Park", "email": NEWCOMER, "role": role}
    return harness.client.post("/api/team", headers=practice.admin, json=body)


async def test_two_team_invites_sent_at_once_make_one_account_and_the_second_is_told(harness):
    practice = await practice_with_provider(harness)
    body = {"name": "Lee Park", "email": NEWCOMER, "role": "coder"}

    replies = await asyncio.gather(*(harness.client.post("/api/team", headers=practice.admin, json=body) for _ in "ab"))

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) == ALREADY_MEMBER
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)


async def test_two_practices_inviting_one_new_email_at_once_both_get_the_person(harness):
    lakeside = await practice_with_provider(harness)
    riverbend = await practice_with_provider(harness, name="Riverbend", admin_email="admin@riverbend.example.com")
    body = {"name": "Lee Park", "email": NEWCOMER, "role": "coder"}

    replies = await asyncio.gather(
        *(harness.client.post("/api/team", headers=practice.admin, json=body) for practice in (lakeside, riverbend))
    )

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    assert replies[0].json()["id"] == replies[1].json()["id"]
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 2)


async def test_two_providers_with_one_email_invited_at_once_make_one_sign_in(harness):
    practice = await practice_with_provider(harness)
    twin = await second_provider(harness, practice, email=VARGA)

    replies = await asyncio.gather(invite_to_sign_in(harness, practice), invite_to_sign_in(harness, twin))

    assert _statuses(replies) == [204, 409], [reply.text for reply in replies]
    assert _refusal(replies) == TEAM_EMAIL
    assert (await _accounts(VARGA), await _memberships(VARGA)) == (1, 1)


async def test_hq_appointing_one_new_admin_twice_at_once_invites_one_account(harness):
    practice = await practice_with_provider(harness)
    hq = await hq_of(harness, practice)

    replies = await asyncio.gather(*(appoint(harness, hq, practice.id) for _ in "ab"))

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    assert sorted(reply.json()["outcome"] for reply in replies) == ["invited", "promoted"]
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)


async def test_hq_naming_one_new_admin_in_two_organizations_at_once_makes_one_account(harness):
    group = await organization_of_two(harness)
    created = await harness.client.post(
        "/api/hq/organizations", headers=group.hq, json={"name": "Harbor Health", "plan": "per_chart"}
    )
    assert created.status_code == 200, created.text
    body = {"name": "Casey Fox", "email": NEWCOMER, "reason": "Finance lead"}

    replies = await asyncio.gather(
        *(
            harness.client.post(f"/api/hq/organizations/{organization_id}/admins", headers=group.hq, json=body)
            for organization_id in (group.id, created.json()["id"])
        )
    )

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    async with SessionFactory() as db:
        admins = await db.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(User.email == NEWCOMER)
        )
    assert (await _accounts(NEWCOMER), admins) == (1, 2)


async def test_an_organization_adding_one_new_person_twice_at_once_adds_them_once(harness):
    group = await organization_of_two(harness)
    body = {"name": "Pat Lee", "email": NEWCOMER, "practices": [{"practice_id": group.lakeside.id, "role": "coder"}]}

    replies = await asyncio.gather(
        *(
            harness.client.post(organization_path(group, "/people"), headers=group.lakeside.admin, json=body)
            for _ in "ab"
        )
    )

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) == ALREADY_THERE.format(name="Lakeside")
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)


async def test_two_people_added_at_once_to_the_same_practices_listed_in_opposite_order_are_both_added(harness):
    group = await organization_of_two(harness)
    listed = (group.lakeside.id, group.riverbend.id)
    people = (("Pat Lee", NEWCOMER, listed), ("Sam Roy", OTHER_NEWCOMER, listed[::-1]))
    bodies = [
        {"name": name, "email": email, "practices": [{"practice_id": item, "role": "coder"} for item in order]}
        for name, email, order in people
    ]

    replies = await asyncio.gather(
        *(
            harness.client.post(organization_path(group, "/people"), headers=group.lakeside.admin, json=body)
            for body in bodies
        )
    )

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    assert (await _memberships(NEWCOMER), await _memberships(OTHER_NEWCOMER)) == (2, 2)


async def test_two_hq_invites_sent_at_once_make_one_account_and_the_second_is_told(harness, two_hosts):
    hq = await first_hq(harness, {})

    replies = await asyncio.gather(*(invite_hq(harness, hq, email=NEWCOMER) for _ in "ab"))

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) == EMAIL_TAKEN
    assert await _accounts(NEWCOMER) == 1


async def test_an_email_sign_up_and_an_invite_for_one_new_email_at_once_make_one_account(harness):
    practice = await practice_with_provider(harness)

    invited, signed_up = await asyncio.gather(
        _team_invite(harness, practice), harness.client.post("/api/signup", json=signup_body(email=NEWCOMER))
    )

    assert (invited.status_code, signed_up.status_code) == (200, 204), (invited.text, signed_up.text)
    assert await _accounts(NEWCOMER) == 1


async def test_a_sign_up_with_google_and_an_invite_for_one_new_email_at_once_make_one_account(harness):
    practice = await practice_with_provider(harness)
    await arrive_at_sign_up(harness, email=NEWCOMER)

    replies = await asyncio.gather(
        _team_invite(harness, practice), harness.client.post("/api/signup/identity", json=FORM)
    )

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 2)


async def test_one_sign_up_with_google_sent_twice_at_once_makes_one_practice_and_the_second_is_told(harness):
    await arrive_at_sign_up(harness, email=NEWCOMER)

    replies = await asyncio.gather(*(harness.client.post("/api/signup/identity", json=FORM) for _ in "ab"))

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) == "this sign-up is already complete; sign in"
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER), await _agreements()) == (1, 1, 1)


async def test_joining_by_email_domain_and_an_invite_for_one_new_email_at_once_make_one_account(harness):
    practice = await practice_with_provider(harness)
    await verified_domain(harness, practice.admin, mode="auto")
    assert (await harness.client.post("/api/signup", json=signup_body(email=NEWCOMER))).status_code == 204
    token = join_token(harness, NEWCOMER)

    replies = await asyncio.gather(
        _team_invite(harness, practice), harness.client.post("/api/signup/join", json={"token": token, "join": True})
    )

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) in (ALREADY_MEMBER, HAS_ACCOUNT)
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)


async def test_a_first_single_sign_on_and_an_invite_for_one_new_email_at_once_make_one_account(harness, idp):
    practice = await practice_with_provider(harness)
    setup = await sso_ready(harness, practice, idp, create_people=True, new_person_role="coder")
    started = await start(harness, setup.connection_id)
    facts = assertion_for(setup.connection_id, in_response_to=started.request_id, email=NEWCOMER, name="Lee Park")

    invited, back = await asyncio.gather(
        _team_invite(harness, practice, role="cdi"),
        post_back(harness, setup.connection_id, encoded(signed_response(facts, idp)), started.relay),
    )

    assert back.headers["location"] == sign_in_location("signed_in"), back.text
    assert invited.status_code in (200, 409), invited.text
    assert invited.status_code == 200 or invited.json()["message"] == ALREADY_MEMBER
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)


async def test_hq_adding_a_practice_and_an_invite_for_its_new_admin_at_once_make_one_account(harness):
    practice = await practice_with_provider(harness)
    hq = await hq_of(harness, practice)
    body = {"name": "Harbor", "admin_name": "Lee Park", "admin_email": NEWCOMER, "plan": "per_chart", "seats": 5}

    replies = await asyncio.gather(
        _team_invite(harness, practice), harness.client.post("/api/hq/practices", headers=hq, json=body)
    )

    assert _statuses(replies) == [200, 200], [reply.text for reply in replies]
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 2)


async def test_hq_adding_one_practice_twice_at_once_adds_it_once_and_the_second_is_told(harness):
    practice = await practice_with_provider(harness)
    hq = await hq_of(harness, practice)
    body = {"name": "Harbor", "admin_name": "Lee Park", "admin_email": NEWCOMER, "plan": "per_chart", "seats": 5}

    replies = await asyncio.gather(*(harness.client.post("/api/hq/practices", headers=hq, json=body) for _ in "ab"))

    assert _statuses(replies) == [200, 409], [reply.text for reply in replies]
    assert _refusal(replies) == "Harbor was just added for this admin; refresh the practices"
    assert (await _accounts(NEWCOMER), await _memberships(NEWCOMER)) == (1, 1)
