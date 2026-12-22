import json
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update

from app.adapters.billing_contract import CHARGE_DECLINED
from app.adapters.paypal_billing import PAYPAL
from app.core.db import SessionFactory, exclusive_job
from app.models import ChartUsage, PayPalCharge, PayPalChargeItem, Practice, Subscription, utcnow
from app.services import rate_limits
from app.services.chart_usage import report_chart_reads
from app.services.paypal_charges import CHARGE_LOCK, charge_due_periods
from app.services.rate_limits import RateRule
from app.services.subscription_events import apply_subscription
from tests.api.billing_helpers import stripe_state
from tests.api.organization_helpers import combine, organization_of_two
from tests.builders import kept_on_coding, maintenance, practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT, FakeVaultBilling
from tests.timing import promptly

PRACTICE_ZONE = ZoneInfo("America/Chicago")
TOKEN = "token-SETUP-1"
SECOND_NOTE = "2026-11-25 - PIKE JONAH - 99213 - Progress.pdf"
THIRD_NOTE = "2026-11-25 - VALE ODA - 99213 - Progress.pdf"


def _paypal(harness) -> FakeVaultBilling:
    fake = FakeVaultBilling(PAYPAL)
    harness.billing[PAYPAL] = fake
    return fake


def _next_month_start(after: datetime) -> datetime:
    local = after.astimezone(PRACTICE_ZONE).date()
    first = date(local.year + 1, 1, 1) if local.month == 12 else date(local.year, local.month + 1, 1)
    return datetime.combine(first, time(0, 0), tzinfo=PRACTICE_ZONE).astimezone(UTC)


async def _start(harness, practice, tier: str = "complete") -> str:
    started = await harness.client.post(
        "/api/plan/checkout", headers=practice.admin, json={"tier": tier, "provider": PAYPAL}
    )
    assert started.status_code == 200, started.text
    query = parse_qs(urlsplit(harness.billing[PAYPAL].checkouts[-1].success_url).query)
    assert query["checkout"] == ["paypal"]
    return query["state"][0]


async def _confirm(harness, practice, state: str):
    body = {"setup_token": "SETUP-1", "state": state}
    return await harness.client.post("/api/plan/paypal/confirm", headers=practice.admin, json=body)


async def _subscribe(harness, practice) -> None:
    confirmed = await _confirm(harness, practice, await _start(harness, practice))
    assert confirmed.status_code == 204, confirmed.text


async def _read(harness, practice, icd_catalog, file_name: str | None = None) -> None:
    if file_name:
        sent = await upload_note(harness, practice, file_name=file_name, body=f"{NOTE_TEXT} {file_name}")
    else:
        sent = await upload_note(harness, practice)
    assert sent.status_code == 200, sent.text
    await read_next_note(harness, icd_catalog)


async def _subscription(practice_id: str) -> Subscription:
    async with SessionFactory() as db:
        return await db.scalar(select(Subscription).where(Subscription.practice_id == practice_id))


async def _end_period_now() -> datetime:
    ended = utcnow()
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(Subscription).values(current_period_end=ended))
        await db.commit()
    return ended


async def _charge(harness, now: datetime) -> int:
    async with SessionFactory() as db:
        return await charge_due_periods(db, harness.billing, now)


async def _count(model) -> int:
    async with SessionFactory() as db:
        return int(await db.scalar(select(func.count()).select_from(model)))


async def test_paypal_is_offered_at_checkout_only_once_it_is_set_up(harness):
    assert (await harness.client.get("/api/plans")).json()["providers"] == ["stripe"]
    _paypal(harness)
    assert (await harness.client.get("/api/plans")).json()["providers"] == ["stripe", "paypal"]


async def test_a_saved_paypal_account_opens_a_monthly_subscription_on_the_chosen_tier(harness):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    before = utcnow()

    await _subscribe(harness, practice)

    assert fake.vaulted == ["SETUP-1"]
    row = await _subscription(practice.id)
    assert (row.provider, row.subscription_id, row.customer_id, row.status, row.plan) == (
        PAYPAL,
        TOKEN,
        "payer-1",
        "active",
        "per_chart",
    )
    assert row.current_period_end == _next_month_start(before)
    plan = (await harness.client.get("/api/plan", headers=practice.admin)).json()
    assert (plan["standing"], plan["subscription"]["provider"], plan["subscription"]["managed_by"]) == (
        "active",
        PAYPAL,
        "cancel",
    )


async def test_a_paypal_return_is_refused_for_another_practice_or_when_it_was_not_signed_by_bodha(harness):
    _paypal(harness)
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    state = await _start(harness, lakeside)

    assert (await _confirm(harness, hillside, state)).status_code == 403
    assert (await _confirm(harness, lakeside, "not-a-signed-state")).status_code == 422
    assert await _subscription(hillside.id) is None
    assert await _subscription(lakeside.id) is None


async def test_each_chart_is_charged_once_at_its_own_rate_in_the_month_after_it_was_read(harness, icd_catalog):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    await kept_on_coding(practice.id)
    confirmed = await _confirm(harness, practice, await _start(harness, practice, "coding"))
    assert confirmed.status_code == 204, confirmed.text
    await _read(harness, practice, icd_catalog)
    raised = await harness.client.put("/api/plan/tier", headers=practice.admin, json={"tier": "complete"})
    assert raised.status_code == 204, raised.text
    await _read(harness, practice, icd_catalog, SECOND_NOTE)
    async with SessionFactory() as db:
        assert await report_chart_reads(db, harness.billing) == 0
        rates = sorted((await db.scalars(select(ChartUsage.rate_cents))).all())
    assert rates == [20, 50]
    ended = await _end_period_now()

    assert await _charge(harness, ended + timedelta(seconds=1)) == 1
    assert await _charge(harness, ended + timedelta(seconds=1)) == 0

    [charge] = fake.charges
    async with SessionFactory() as db:
        stored = await db.scalar(select(PayPalCharge))
    assert (charge.payment_token, charge.amount_cents, charge.reference) == (TOKEN, 70, stored.id)
    assert charge.request_id == f"bodha-{stored.id}-1"
    assert (stored.amount_cents, stored.charts) == (70, 2)
    assert (await _subscription(practice.id)).current_period_end == _next_month_start(ended)
    assert harness.billing["stripe"].reads == []

    await _read(harness, practice, icd_catalog, THIRD_NOTE)
    later = await _end_period_now()
    assert await _charge(harness, later + timedelta(seconds=1)) == 1
    assert [item.amount_cents for item in fake.charges] == [70, 50]
    assert await _count(PayPalChargeItem) == 3


async def test_a_declined_charge_is_retried_a_day_later_and_makes_the_subscription_past_due_on_the_third(
    harness, icd_catalog
):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    await _subscribe(harness, practice)
    await _read(harness, practice, icd_catalog)
    fake.outcomes = [CHARGE_DECLINED, CHARGE_DECLINED, CHARGE_DECLINED]
    ended = await _end_period_now()
    now = utcnow()

    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice.id).values(renews_on=ended.date()))
        await db.commit()
    open_until = (ended + timedelta(days=7)).astimezone(PRACTICE_ZONE).date()
    for days in (0, 0, 2, 4):
        assert await _charge(harness, now + timedelta(days=days)) == 0
        async with SessionFactory() as db:
            assert (await db.get_one(Practice, practice.id)).renews_on >= open_until
    assert len(fake.charges) == 3
    assert [charge.request_id[-2:] for charge in fake.charges] == ["-1", "-2", "-3"]
    assert (await _subscription(practice.id)).status == "past_due"

    assert await _charge(harness, now + timedelta(days=6)) == 1
    row = await _subscription(practice.id)
    assert (row.status, row.past_due_since, row.current_period_end) == ("active", None, _next_month_start(ended))


async def test_monthly_charges_are_made_by_one_worker_at_a_time_and_each_only_once(harness, icd_catalog):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    await _subscribe(harness, practice)
    await _read(harness, practice, icd_catalog)
    ended = await _end_period_now()

    async with SessionFactory() as holder, exclusive_job(holder, CHARGE_LOCK) as held:
        assert held
        assert await promptly(_charge(harness, ended + timedelta(seconds=1))) == 0
        assert (fake.charges, await _count(PayPalCharge)) == ([], 0)

    assert await _charge(harness, ended + timedelta(seconds=1)) == 1
    assert await _charge(harness, ended + timedelta(seconds=1)) == 0
    assert (len(fake.charges), await _count(PayPalCharge)) == (1, 1)


async def test_a_month_without_charts_charges_nothing_and_moves_to_the_next_month(harness):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    await _subscribe(harness, practice)
    ended = await _end_period_now()

    assert await _charge(harness, ended + timedelta(seconds=1)) == 1

    assert fake.charges == []
    assert await _count(PayPalCharge) == 0
    assert (await _subscription(practice.id)).current_period_end == _next_month_start(ended)


async def test_a_cancel_charges_the_last_month_then_removes_the_saved_account(harness, icd_catalog):
    fake = _paypal(harness)
    practice = await practice_with_provider(harness)
    await _subscribe(harness, practice)
    await _read(harness, practice, icd_catalog)
    assert (await harness.client.post("/api/plan/cancel", headers=practice.admin)).status_code == 204
    assert (await _subscription(practice.id)).cancel_at_period_end is True
    ended = await _end_period_now()

    assert await _charge(harness, ended + timedelta(seconds=1)) == 1

    assert ([charge.amount_cents for charge in fake.charges], fake.forgotten) == ([50], [TOKEN])
    assert (await _subscription(practice.id)).status == "canceled"


async def test_a_paypal_webhook_needs_a_valid_signature_and_a_removed_account_ends_the_subscription(harness):
    _paypal(harness)
    practice = await practice_with_provider(harness)
    await _subscribe(harness, practice)
    event = {"id": "WH-1", "type": "VAULT.PAYMENT-TOKEN.DELETED", "token": TOKEN}

    forged = await harness.client.post(
        "/api/billing-webhooks/paypal", content=json.dumps(event), headers={"x-test-signature": "forged"}
    )
    assert (forged.status_code, (await _subscription(practice.id)).status) == (400, "active")

    removed = await harness.client.post(
        "/api/billing-webhooks/paypal", content=json.dumps(event), headers={"x-test-signature": "valid"}
    )
    assert (removed.status_code, (await _subscription(practice.id)).status) == (204, "canceled")


async def test_an_organization_pays_for_the_charts_a_practice_read_under_it_after_the_practice_leaves(
    harness, icd_catalog
):
    fake = _paypal(harness)
    group = await organization_of_two(harness)
    await combine(harness, group, group.riverbend.id)
    state = stripe_state(None, organization_id=group.id, subscription_id=TOKEN)
    async with SessionFactory() as db:
        await apply_subscription(db, PAYPAL, state, payment=None, now=utcnow())
        await db.commit()
    await _read(harness, group.riverbend, icd_catalog)
    await combine(harness, group, group.riverbend.id, combined=False)
    ended = await _end_period_now()

    async with SessionFactory() as db:
        own = stripe_state(group.riverbend.id, subscription_id="token-own", current_period_end=ended)
        await apply_subscription(db, PAYPAL, own, payment=None, now=ended - timedelta(days=1))
        await db.commit()
    assert await _charge(harness, ended + timedelta(seconds=1)) == 2

    assert [(charge.payment_token, charge.amount_cents) for charge in fake.charges] == [(TOKEN, 50)]


async def test_paypal_events_from_one_address_are_limited_well_above_what_paypal_sends(harness, monkeypatch):
    _paypal(harness)
    assert (rate_limits.PAYPAL_EVENTS_PER_IP.limit, rate_limits.PAYPAL_EVENTS_PER_IP.window) == (
        600,
        timedelta(minutes=15),
    )
    monkeypatch.setattr(rate_limits, "PAYPAL_EVENTS_PER_IP", RateRule("paypal_event_ip", 2, timedelta(minutes=15)))

    answers = [
        await harness.client.post(
            "/api/billing-webhooks/paypal", content=b'{"id": "WH-2"}', headers={"x-test-signature": "forged"}
        )
        for _ in range(3)
    ]

    assert [answer.status_code for answer in answers] == [400, 400, 429]
