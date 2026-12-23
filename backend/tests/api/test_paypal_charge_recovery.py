from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.adapters.billing_contract import (
    CHARGE_DECLINED,
    CHARGE_PENDING,
    PAYMENT_FAILED,
    PAYMENT_SUCCEEDED,
    ChargeRequest,
    ChargeResult,
)
from app.adapters.paypal_billing import PAYPAL
from app.core.db import SessionFactory
from app.models import PayPalCharge, PayPalChargeAttempt, Subscription, utcnow
from app.services.paypal_charges import charge_due_periods
from app.services.subscription_events import apply_subscription
from tests.api.billing_helpers import stripe_state
from tests.api.organization_helpers import organization_of_two
from tests.builders import Harness, Practice, maintenance, practice_with_provider, read_next_note, upload_note
from tests.fakes import FakeVaultBilling

TOKEN = "token-lakeside"
SOON = timedelta(seconds=1)


def _paypal(harness: Harness) -> FakeVaultBilling:
    fake = FakeVaultBilling(PAYPAL)
    harness.billing[PAYPAL] = fake
    return fake


async def _paying_practice(harness: Harness, icd_catalog, *, token: str = TOKEN, **who: str) -> Practice:
    practice = await practice_with_provider(harness, **who)
    async with SessionFactory() as db:
        state = stripe_state(practice.id, subscription_id=token)
        await apply_subscription(db, PAYPAL, state, payment=None, now=utcnow())
        await db.commit()
    assert (await upload_note(harness, practice)).status_code == 200
    await read_next_note(harness, icd_catalog)
    return practice


async def _end_period_now() -> datetime:
    ended = utcnow()
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(Subscription).values(current_period_end=ended))
        await db.commit()
    return ended


async def _charge(harness: Harness, now: datetime) -> int:
    async with SessionFactory() as db:
        return await charge_due_periods(db, harness.billing, now)


async def _charges() -> list[PayPalCharge]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(PayPalCharge))).all())


async def _outcomes() -> list[str]:
    async with SessionFactory() as db:
        query = select(PayPalChargeAttempt.outcome).order_by(PayPalChargeAttempt.created_at, PayPalChargeAttempt.id)
        return list((await db.scalars(query)).all())


async def _subscription(token: str = TOKEN) -> Subscription:
    async with SessionFactory() as db:
        return (await db.scalars(select(Subscription).where(Subscription.subscription_id == token))).one()


async def _capture(harness: Harness, event_id: str, kind: str, payment: str, charge_id: str) -> None:
    event = {"id": event_id, "type": kind, "payment": payment, "charge": charge_id}
    answer = await harness.client.post(
        "/api/billing-webhooks/paypal", content=json.dumps(event), headers={"x-test-signature": "valid"}
    )
    assert answer.status_code == 204, answer.text


async def test_a_charge_that_was_stopped_before_its_answer_is_asked_again_by_the_same_request(
    harness, icd_catalog, monkeypatch
):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    ended = await _end_period_now()
    charge, kept = fake.charge, []

    async def stops_after_paypal_took_it(request: ChargeRequest) -> ChargeResult:
        kept.extend(row.id for row in await _charges())
        await charge(request)
        raise RuntimeError("the worker stopped")

    monkeypatch.setattr(fake, "charge", stops_after_paypal_took_it)
    with pytest.raises(RuntimeError, match="the worker stopped"):
        await _charge(harness, ended + SOON)
    monkeypatch.setattr(fake, "charge", charge)

    assert (kept, await _outcomes()) == ([fake.charges[0].reference], [])
    assert (await _subscription()).current_period_end == ended
    assert await _charge(harness, ended + SOON) == 1
    assert [sent.request_id for sent in fake.charges] == [f"bodha-{kept[0]}-1"] * 2
    assert (len(await _charges()), await _outcomes()) == (1, ["completed"])
    assert (await _subscription()).current_period_end > ended


async def test_a_charge_without_an_answer_is_asked_again_by_the_same_request(harness, icd_catalog):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    ended = await _end_period_now()
    fake.unavailable = True
    assert await _charge(harness, ended + SOON) == 0
    fake.unavailable = False

    assert await _charge(harness, ended + SOON) == 1

    assert len({sent.request_id for sent in fake.charges}) == 1
    assert await _outcomes() == ["unanswered", "completed"]


async def test_a_charge_paypal_says_was_already_paid_is_settled(harness, icd_catalog, monkeypatch):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    ended = await _end_period_now()

    async def paid_before(request: ChargeRequest) -> ChargeResult:
        return ChargeResult(CHARGE_DECLINED, None, "DUPLICATE_INVOICE_ID")

    monkeypatch.setattr(fake, "charge", paid_before)

    assert await _charge(harness, ended + SOON) == 1
    assert await _outcomes() == ["completed"]


async def test_one_subscription_that_fails_leaves_the_others_charged(harness, icd_catalog, monkeypatch):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    other = "token-hillside"
    await _paying_practice(harness, icd_catalog, token=other, name="Hillside", admin_email="admin@hillside.example.com")
    ended = await _end_period_now()
    charge = fake.charge

    async def fails_for_lakeside(request: ChargeRequest) -> ChargeResult:
        if request.payment_token == TOKEN:
            raise RuntimeError("an answer Bodha does not know")
        return await charge(request)

    monkeypatch.setattr(fake, "charge", fails_for_lakeside)

    with pytest.raises(RuntimeError, match="does not know"):
        await _charge(harness, ended + SOON)

    assert [sent.payment_token for sent in fake.charges] == [other]
    assert (await _subscription()).current_period_end == ended
    assert (await _subscription(other)).current_period_end > ended


@pytest.mark.parametrize("answered", [True, False])
async def test_a_capture_paypal_reports_settles_a_charge_without_a_known_result(
    harness, icd_catalog, monkeypatch, answered
):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    ended = await _end_period_now()
    if answered:
        fake.unavailable = True
        assert await _charge(harness, ended + SOON) == 0
    else:

        async def stops(request: ChargeRequest) -> ChargeResult:
            fake.charges.append(request)
            raise RuntimeError("the worker stopped")

        monkeypatch.setattr(fake, "charge", stops)
        with pytest.raises(RuntimeError):
            await _charge(harness, ended + SOON)
    [charge] = await _charges()
    await _capture(harness, "WH-1", "PAYMENT.CAPTURE.COMPLETED", PAYMENT_SUCCEEDED, charge.id)

    assert await _charge(harness, ended + SOON) == 1

    assert len(fake.charges) == 1
    assert (await _outcomes())[-1] == "completed"


async def test_a_capture_denied_while_the_answer_is_on_its_way_stands(harness, icd_catalog, monkeypatch):
    fake = _paypal(harness)
    await _paying_practice(harness, icd_catalog)
    ended = await _end_period_now()

    async def pending_and_denied(request: ChargeRequest) -> ChargeResult:
        await _capture(harness, "WH-1", "PAYMENT.CAPTURE.DENIED", PAYMENT_FAILED, request.reference)
        return ChargeResult(CHARGE_PENDING, "order-1", None)

    monkeypatch.setattr(fake, "charge", pending_and_denied)

    assert await _charge(harness, ended + SOON) == 0
    assert await _outcomes() == ["declined"]


@pytest.mark.parametrize(("cancelled", "status", "forgotten"), [(False, "active", []), (True, "canceled", [TOKEN])])
async def test_an_organization_without_combined_practices_still_reaches_its_next_month_or_its_end(
    harness, cancelled, status, forgotten
):
    fake = _paypal(harness)
    group = await organization_of_two(harness)
    state = stripe_state(None, organization_id=group.id, subscription_id=TOKEN, cancel_at_period_end=cancelled)
    async with SessionFactory() as db:
        await apply_subscription(db, PAYPAL, state, payment=None, now=utcnow())
        await db.commit()
    ended = await _end_period_now()

    assert await _charge(harness, ended + SOON) == 1
    assert await _charge(harness, ended + SOON) == 0

    row = await _subscription()
    assert (row.status, fake.charges, fake.forgotten) == (status, [], forgotten)
    assert (row.current_period_end > ended) is not cancelled
