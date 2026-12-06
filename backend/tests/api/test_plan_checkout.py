from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import update

from app.adapters.billing_contract import ChartPrice
from app.core.calendar import month_of, today_in
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Practice
from app.services.service_tiers import TIER_NOT_OFFERED
from app.services.subscriptions import CHOOSE_AT_CHECKOUT, RATE_ARRANGED
from tests.api.billing_helpers import LAST_PAID_DAY, add_provider, practice_on_plan, send_event, stripe_state
from tests.builders import invite_member, kept_on_coding, practice_with_provider, sign_in

PRACTICE_ZONE = ZoneInfo("America/Chicago")
CHECKOUT = {"tier": "complete"}
PLAN_ROUTES = (
    ("GET", "/api/plan"),
    ("POST", "/api/plan/checkout"),
    ("PUT", "/api/plan/tier"),
    ("POST", "/api/plan/portal"),
    ("POST", "/api/plan/cancel"),
)


async def _hq(harness, practice) -> dict[str, str]:
    return await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)


async def _service(harness, practice) -> dict:
    return (await harness.client.get("/api/plan", headers=practice.admin)).json()["service"]


async def test_the_catalog_is_public_and_offers_complete_per_chart_beside_the_trial_and_enterprise(harness):
    catalog = (await harness.client.get("/api/plans")).json()
    assert (catalog["providers"], catalog["trial_days"]) == (["stripe"], 14)
    assert [(plan["key"], plan["pricing"]) for plan in catalog["plans"]] == [
        ("trial", "free"),
        ("per_chart", "per_chart"),
        ("enterprise", "custom"),
    ]
    assert [(tier["tier"], tier["rate_cents"], tier["asks_providers"]) for tier in catalog["tiers"]] == [
        ("complete", 50, True),
    ]
    assert catalog["tiers"][0]["checks"] == ["audit", "cdi", "em", "hcc", "icd", "mips"]
    per_chart = catalog["plans"][1]
    assert (per_chart["max_users"], per_chart["max_providers"]) == (None, None)


async def test_only_an_admin_reaches_plan_and_billing(harness):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Lee", email="casey@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "casey@lakeside.example.com", secret_box=practice.secrets)
    for method, path in PLAN_ROUTES:
        body = CHECKOUT if path.endswith(("checkout", "tier")) else None
        response = await harness.client.request(method, path, headers=coder, json=body)
        assert response.status_code == 403, path
    assert harness.billing["stripe"].checkouts == []


async def test_checkout_asks_for_the_chosen_tier_per_chart_whatever_the_number_of_providers(harness):
    practice = await practice_with_provider(harness)
    for _ in range(4):
        assert (await add_provider(harness, practice)).status_code == 200
    response = await harness.client.post("/api/plan/checkout", headers=practice.admin, json=CHECKOUT)
    assert response.json() == {"url": "https://pay.example.com/stripe/checkout"}
    [sent] = harness.billing["stripe"].checkouts
    assert (sent.practice_id, sent.organization_id, sent.prices, sent.tier) == (
        practice.id,
        None,
        (ChartPrice("complete", 50, standard=True),),
        "complete",
    )
    plan_url = f"{get_settings().app_url}/settings/plan"
    assert (sent.email, sent.customer_id, sent.success_url, sent.cancel_url) == (
        "admin@lakeside.example.com",
        None,
        f"{plan_url}?checkout=done",
        f"{plan_url}?checkout=cancelled",
    )
    assert (await _service(harness, practice))["tier"] == "complete"


async def test_checkout_offers_only_complete_and_refuses_a_practice_already_paying(harness):
    practice = await practice_with_provider(harness)
    unknown = await harness.client.post("/api/plan/checkout", headers=practice.admin, json={"tier": "premium"})
    retired = await harness.client.post("/api/plan/checkout", headers=practice.admin, json={"tier": "queries"})
    coding = await harness.client.post("/api/plan/checkout", headers=practice.admin, json={"tier": "coding"})
    assert (unknown.status_code, retired.status_code) == (422, 422)
    assert (coding.status_code, coding.json()["message"]) == (409, TIER_NOT_OFFERED)
    assert harness.billing["stripe"].checkouts == []
    assert (await send_event(harness, "evt_1", stripe_state(practice.id))).status_code == 204
    again = await harness.client.post("/api/plan/checkout", headers=practice.admin, json=CHECKOUT)
    assert (again.status_code, again.json()["message"]) == (409, "this practice already has a subscription")


async def test_a_rate_arranged_by_hq_is_charged_at_checkout_and_holds_its_tier(harness):
    practice = await practice_with_provider(harness)
    arranged = await harness.client.put(
        f"/api/hq/practices/{practice.id}/service-tier",
        headers=await _hq(harness, practice),
        json={"tier": "complete", "rate_cents": 60},
    )
    assert arranged.status_code == 204, arranged.text
    other = await harness.client.post("/api/plan/checkout", headers=practice.admin, json={"tier": "coding"})
    assert (other.status_code, other.json()["message"]) == (409, RATE_ARRANGED)
    same = await harness.client.post("/api/plan/checkout", headers=practice.admin, json={"tier": "complete"})
    assert same.status_code == 200, same.text
    [sent] = harness.billing["stripe"].checkouts
    assert sent.prices == (ChartPrice("complete", 60, standard=False),)


async def test_the_subscription_brings_in_the_tier_chosen_at_checkout(harness):
    practice = await practice_with_provider(harness)
    await kept_on_coding(practice.id)
    assert (
        await send_event(harness, "evt_1", stripe_state(practice.id, status="pending", tier="complete"))
    ).status_code == 204
    assert (await _service(harness, practice))["tier"] == "coding"
    assert (await send_event(harness, "evt_2", stripe_state(practice.id, tier="complete"))).status_code == 204
    view = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    assert (view["plan"], view["standing"], view["service"]["tier"], view["service"]["rate_cents"]) == (
        "per_chart",
        "active",
        "complete",
        50,
    )


async def test_a_tier_no_longer_offered_in_a_subscription_is_never_brought_in(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    older = stripe_state(lakeside.id, tier="queries")
    coding = stripe_state(hillside.id, subscription_id="sub_2", customer_id="cus_2", tier="coding")
    assert (await send_event(harness, "evt_1", older)).status_code == 204
    assert (await send_event(harness, "evt_2", coding)).status_code == 204
    assert (await _service(harness, lakeside))["tier"] == "complete"
    assert (await _service(harness, hillside))["tier"] == "complete"


async def test_a_subscribed_coding_practice_moves_itself_to_complete_and_never_back(harness):
    practice = await practice_with_provider(harness)
    await kept_on_coding(practice.id)
    early = await harness.client.put("/api/plan/tier", headers=practice.admin, json={"tier": "complete"})
    assert (early.status_code, early.json()["message"]) == (409, CHOOSE_AT_CHECKOUT)
    await send_event(harness, "evt_1", stripe_state(practice.id, chart_tiers=("coding",)))

    changed = await harness.client.put("/api/plan/tier", headers=practice.admin, json={"tier": "complete"})
    back = await harness.client.put("/api/plan/tier", headers=practice.admin, json={"tier": "coding"})

    assert changed.status_code == 204, changed.text
    assert (back.status_code, back.json()["message"]) == (409, TIER_NOT_OFFERED)
    assert harness.billing["stripe"].covered == [("sub_1", ChartPrice("complete", 50, standard=True))]
    service = await _service(harness, practice)
    assert (service["tier"], service["rate_cents"], service["custom_rate"]) == ("complete", 50, False)
    session = (await harness.client.get("/api/auth/me", headers=practice.admin)).json()
    assert session["practice"]["entitled_checks"] == {
        "em": True,
        "icd": True,
        "cdi": True,
        "audit": True,
        "mips": True,
        "hcc": True,
    }


async def test_the_plan_screen_shows_trial_days_usage_against_the_trial_limits_and_the_tier(harness):
    practice = await practice_on_plan(harness, "trial", seats=10)
    ends = datetime.now(PRACTICE_ZONE).date() + timedelta(days=5)
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice.id).values(renews_on=ends))
        await db.commit()
    assert (await add_provider(harness, practice)).status_code == 200
    view = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    assert view == {
        "plan": "trial",
        "standing": "trial",
        "renews_on": ends.isoformat(),
        "trial_days_left": 5,
        "ending_soon": False,
        "users": 1,
        "user_limit": 5,
        "providers": 1,
        "provider_limit": 2,
        "subscription": None,
        "service": {
            "tier": "complete",
            "rate_cents": 50,
            "default_rate_cents": 50,
            "custom_rate": False,
            "enterprise": False,
            "month": month_of(today_in(PRACTICE_ZONE)),
            "charts": 0,
            "amount_cents": 0,
        },
    }


async def test_a_subscriber_manages_billing_in_the_portal_and_cancels_until_the_period_ends(harness):
    practice = await practice_with_provider(harness)
    assert (await harness.client.post("/api/plan/portal", headers=practice.admin)).status_code == 404
    await send_event(harness, "evt_1", stripe_state(practice.id))
    portal = await harness.client.post("/api/plan/portal", headers=practice.admin)
    assert portal.json() == {"url": "https://pay.example.com/stripe/manage/sub_1"}
    view = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    assert (view["subscription"]["managed_by"], view["subscription"]["interval"]) == ("portal", "monthly")
    assert (await harness.client.post("/api/plan/cancel", headers=practice.admin)).status_code == 204
    assert harness.billing["stripe"].cancelled == ["sub_1"]
    ended = stripe_state(practice.id, status="canceled", cancel_at_period_end=True, current_period_end=None)
    await send_event(harness, "evt_2", ended)
    view = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    last_day = LAST_PAID_DAY.isoformat()
    assert (view["standing"], view["renews_on"], view["subscription"]["current_period_end"]) == (
        "canceled",
        last_day,
        last_day,
    )
    assert (await harness.client.post("/api/plan/cancel", headers=practice.admin)).status_code == 409
