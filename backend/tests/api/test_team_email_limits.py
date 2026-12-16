from tests.api.billing_helpers import practice_on_plan
from tests.api.provider_account_helpers import invite_to_sign_in, sign_in_path
from tests.builders import accept_invite, practice_with_provider

RITA = "rita@lakeside.example.com"
A_DAY = (429, "Too many attempts. Try again in 1440 minutes.")
AN_HOUR = (429, "Too many attempts. Try again in 60 minutes.")


def member(number: int) -> dict[str, str]:
    return {"name": f"Member {number}", "email": f"member{number}@lakeside.example.com", "role": "coder"}


async def test_staff_send_one_address_at_most_ten_emails_a_day(harness):
    practice = await practice_with_provider(harness)
    invited = await harness.client.post(
        "/api/team", headers=practice.admin, json={"name": "Rita Gomez", "email": RITA, "role": "coder"}
    )
    assert invited.status_code == 200, invited.text
    person = f"/api/team/{invited.json()['id']}"
    for _ in range(8):
        assert (await harness.client.post(f"{person}/resend-invite", headers=practice.admin)).status_code == 204
    await accept_invite(harness)
    assert (await harness.client.post(f"{person}/reset-password", headers=practice.admin)).status_code == 204

    refused = await harness.client.post(f"{person}/reset-password", headers=practice.admin)

    assert (refused.status_code, refused.json()["message"]) == A_DAY
    assert [to for to, _ in harness.messenger.sent].count(RITA) == 10


async def test_provider_sign_in_invites_count_toward_the_same_daily_limit(harness):
    practice = await practice_with_provider(harness)
    assert (await invite_to_sign_in(harness, practice)).status_code == 204
    resend = sign_in_path(practice.provider_id, "/resend")
    for _ in range(9):
        assert (await harness.client.post(resend, headers=practice.admin)).status_code == 204

    refused = await harness.client.post(resend, headers=practice.admin)

    assert (refused.status_code, refused.json()["message"]) == A_DAY


async def test_a_practice_sends_at_most_one_hundred_team_emails_an_hour(harness):
    practice = await practice_on_plan(harness, "per_chart", seats=150)
    for number in range(100):
        added = await harness.client.post("/api/team", headers=practice.admin, json=member(number))
        assert added.status_code == 200, added.text

    refused = await harness.client.post("/api/team", headers=practice.admin, json=member(100))

    assert (refused.status_code, refused.json()["message"]) == AN_HOUR
