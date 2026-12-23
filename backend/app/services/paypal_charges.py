from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import (
    CHARGE_COMPLETED,
    CHARGE_DECLINED,
    CHARGE_PENDING,
    PAYMENT_FAILED,
    PAYMENT_SUCCEEDED,
    BillingProvider,
    BillingUnavailable,
    ChargeRequest,
    ChargeResult,
    ProcessorSubscription,
    VaultBilling,
)
from app.adapters.paypal_billing import CAPTURE_EVENTS, PAYPAL, TOKEN_DELETED
from app.core.calendar import month_of, zone_named
from app.core.config import get_settings
from app.core.db import exclusive_job, hold_transaction_lock
from app.core.each import each_apart
from app.models import (
    PAYPAL_DETAIL_LENGTH,
    ChartUsage,
    Organization,
    PayPalCharge,
    PayPalChargeAttempt,
    PayPalChargeItem,
    Practice,
    Subscription,
    utcnow,
)
from app.services.organization_billing import ORGANIZATION_ZONE, combined_practices
from app.services.paypal_vault import next_period_end
from app.services.plan_limits import LIVE_STATUSES
from app.services.subscription_events import first_delivery, write_subscription
from app.services.subscription_state import keep_open_until

__all__ = [
    "CHARGE_LOCK",
    "DECLINE_RETRY_AFTER",
    "MAX_DECLINES",
    "charge_due_periods",
    "receive_paypal_webhook",
    "request_id",
]

logger = logging.getLogger("bodha.billing")
MAX_DECLINES = 3
DECLINE_RETRY_AFTER = timedelta(days=1)
CHARGE_LOCK = "paypal monthly charges"
UNANSWERED = "unanswered"
PAID_BEFORE = "DUPLICATE_INVOICE_ID"
NOTHING, SETTLED, WAITING, FAILING = "nothing", "settled", "waiting", "failing"
DESCRIPTION = "Bodha Assure charts read through {month}"
WEBHOOK_REQUEST = "webhook"
IN_DOUBT = (CHARGE_PENDING, UNANSWERED)
EVENT_OUTCOMES = {PAYMENT_SUCCEEDED: CHARGE_COMPLETED, PAYMENT_FAILED: CHARGE_DECLINED}


def request_id(charge_id: str, declines: int) -> str:
    return f"bodha-{charge_id}-{declines + 1}"


async def charge_due_periods(db: AsyncSession, providers: Mapping[str, BillingProvider], now: datetime) -> int:
    provider = providers.get(PAYPAL)
    if not isinstance(provider, VaultBilling):
        return 0
    async with exclusive_job(db, CHARGE_LOCK) as held:
        return await _charge_due(db, provider, now) if held else 0


async def _charge_due(db: AsyncSession, provider: VaultBilling, now: datetime) -> int:
    due = await db.scalars(
        select(Subscription.id).where(
            Subscription.provider == PAYPAL,
            Subscription.status.in_(LIVE_STATUSES),
            Subscription.current_period_end <= now,
        )
    )

    async def settle(subscription_id: str) -> int:
        settled = await _settle(db, provider, subscription_id, now)
        await db.commit()
        return settled

    return await each_apart(db, due.all(), settle, job="PayPal monthly charges")


async def _settle(db: AsyncSession, provider: VaultBilling, subscription_id: str, now: datetime) -> int:
    row = await db.get_one(Subscription, subscription_id)
    period = (row.subscription_id, row.current_period_end)
    outcomes = [await _charge_practice(db, provider, row, practice, now) for practice in await _paying(db, row)]
    await db.commit()
    db.expunge_all()
    row = await db.get_one(Subscription, subscription_id, with_for_update=True)
    if row.status not in LIVE_STATUSES or (row.subscription_id, row.current_period_end) != period:
        return 0
    return await _close_period(db, provider, row, outcomes)


async def _close_period(db: AsyncSession, provider: VaultBilling, row: Subscription, outcomes: Sequence[str]) -> int:
    practices = await _paying(db, row)
    if all(outcome in (NOTHING, SETTLED) for outcome in outcomes):
        await _advance(db, provider, row, practices, paid=SETTLED in outcomes)
        return 1
    if FAILING in outcomes and row.status != "past_due":
        await _apply(db, row, practices, period_end=row.current_period_end, status="active", payment=PAYMENT_FAILED)
    elif row.status != "past_due":
        await _hold_open(db, row)
    return 0


async def _hold_open(db: AsyncSession, row: Subscription) -> None:
    if row.current_period_end is None:
        return
    until = row.current_period_end + timedelta(days=get_settings().billing_grace_days)
    if row.organization_id is None:
        practice = await db.get_one(Practice, row.practice_id, with_for_update=True)
        keep_open_until(practice, until.astimezone(zone_named(practice.time_zone)).date())
        return
    organization = await db.get_one(Organization, row.organization_id, with_for_update=True)
    day = until.astimezone(ORGANIZATION_ZONE).date()
    if organization.renews_on is not None:
        organization.renews_on = max(organization.renews_on, day)
    for practice in await combined_practices(db, row.organization_id, lock=True):
        keep_open_until(practice, until.astimezone(zone_named(practice.time_zone)).date())


async def _paying(db: AsyncSession, row: Subscription) -> list[Practice]:
    if row.organization_id is not None:
        combined = await combined_practices(db, row.organization_id)
        return [*combined, *await _left_with_charts(db, row, {practice.id for practice in combined})]
    return [await db.get_one(Practice, row.practice_id)]


async def _left_with_charts(db: AsyncSession, row: Subscription, combined: set[str]) -> list[Practice]:
    unbilled = select(ChartUsage.practice_id).where(*_unbilled(row))
    opened = select(PayPalCharge.practice_id).where(
        PayPalCharge.payment_token == row.subscription_id, PayPalCharge.period_end == row.current_period_end
    )
    query = select(Practice).where(
        or_(Practice.id.in_(unbilled), Practice.id.in_(opened)), Practice.id.not_in(combined)
    )
    return list((await db.scalars(query.order_by(Practice.id))).all())


async def _charge_practice(
    db: AsyncSession, provider: VaultBilling, row: Subscription, practice: Practice, now: datetime
) -> str:
    charge = await _open_charge(db, row, practice)
    if charge is None:
        return NOTHING
    attempts = await _attempts(db, charge.id)
    if any(item.outcome == CHARGE_COMPLETED for item in attempts):
        return SETTLED
    last = attempts[-1] if attempts else None
    if last is not None and last.outcome == CHARGE_PENDING:
        return WAITING
    declines = sum(1 for item in attempts if item.outcome == CHARGE_DECLINED)
    if last is not None and last.outcome == CHARGE_DECLINED and now - last.created_at < DECLINE_RETRY_AFTER:
        return FAILING if declines >= MAX_DECLINES else WAITING
    outcome = await _attempt(db, provider, charge, attempts, _owner_zone_month(row, practice))
    if outcome == CHARGE_COMPLETED:
        return SETTLED
    if outcome == CHARGE_DECLINED and declines + 1 >= MAX_DECLINES:
        return FAILING
    return WAITING


async def _open_charge(db: AsyncSession, row: Subscription, practice: Practice) -> PayPalCharge | None:
    period_end = row.current_period_end
    found = await db.scalar(
        select(PayPalCharge).where(
            PayPalCharge.payment_token == row.subscription_id,
            PayPalCharge.practice_id == practice.id,
            PayPalCharge.period_end == period_end,
        )
    )
    if found is not None:
        return found
    usages = await _unbilled_charts(db, row, practice.id)
    if not usages:
        return None
    charge = PayPalCharge(
        practice_id=practice.id,
        payment_token=row.subscription_id,
        period_end=period_end,
        amount_cents=sum(usage.rate_cents for usage in usages),
        charts=len(usages),
    )
    db.add(charge)
    await db.flush()
    db.add_all(PayPalChargeItem(practice_id=practice.id, charge_id=charge.id, usage_id=usage.id) for usage in usages)
    await db.flush()
    return charge


def _unbilled(row: Subscription) -> tuple[ColumnElement[bool], ...]:
    return (
        ChartUsage.organization_id == row.organization_id
        if row.organization_id is not None
        else ChartUsage.organization_id.is_(None),
        ChartUsage.processor == PAYPAL,
        ChartUsage.read_at < row.current_period_end,
        ChartUsage.rate_cents > 0,
        ChartUsage.id.not_in(select(PayPalChargeItem.usage_id)),
    )


async def _unbilled_charts(db: AsyncSession, row: Subscription, practice_id: str) -> list[ChartUsage]:
    query = select(ChartUsage).where(ChartUsage.practice_id == practice_id, *_unbilled(row))
    return list((await db.scalars(query.order_by(ChartUsage.read_at, ChartUsage.id))).all())


async def _attempts(db: AsyncSession, charge_id: str) -> list[PayPalChargeAttempt]:
    query = select(PayPalChargeAttempt).where(PayPalChargeAttempt.charge_id == charge_id)
    return list((await db.scalars(query.order_by(PayPalChargeAttempt.created_at, PayPalChargeAttempt.id))).all())


async def _attempt(
    db: AsyncSession, provider: VaultBilling, charge: PayPalCharge, earlier: Sequence[PayPalChargeAttempt], month: str
) -> str:
    declines = sum(1 for item in earlier if item.outcome == CHARGE_DECLINED)
    sent = ChargeRequest(
        payment_token=charge.payment_token,
        amount_cents=charge.amount_cents,
        reference=charge.id,
        request_id=request_id(charge.id, declines),
        description=DESCRIPTION.format(month=month),
    )
    await db.commit()
    result = await _asked(provider, sent)
    await _hold_charge(db, charge.id)
    told = (await _attempts(db, charge.id))[len(earlier) :]
    if told and result.outcome != CHARGE_COMPLETED:
        outcome = told[-1].outcome
    else:
        _record(db, charge, sent.request_id, result.outcome, order_id=result.order_id, detail=result.detail)
        outcome = result.outcome
    await db.commit()
    return outcome


async def _asked(provider: VaultBilling, sent: ChargeRequest) -> ChargeResult:
    try:
        result = await provider.charge(sent)
    except BillingUnavailable:
        logger.warning("a PayPal charge got no answer; asking again later")
        return ChargeResult(UNANSWERED, None, None)
    if result.outcome == CHARGE_DECLINED and result.detail == PAID_BEFORE:
        return ChargeResult(CHARGE_COMPLETED, result.order_id, result.detail)
    return result


async def _hold_charge(db: AsyncSession, charge_id: str) -> None:
    await hold_transaction_lock(db, f"paypal-charge:{charge_id}")


def _record(
    db: AsyncSession, charge: PayPalCharge, sent_id: str, outcome: str, *, order_id: str | None, detail: str | None
) -> None:
    db.add(
        PayPalChargeAttempt(
            practice_id=charge.practice_id,
            charge_id=charge.id,
            request_id=sent_id,
            outcome=outcome,
            order_id=order_id,
            detail=detail[:PAYPAL_DETAIL_LENGTH] if detail else None,
        )
    )


def _owner_zone_month(row: Subscription, practice: Practice) -> str:
    zone = ORGANIZATION_ZONE if row.organization_id is not None else zone_named(practice.time_zone)
    ended = row.current_period_end or utcnow()
    return month_of((ended - timedelta(seconds=1)).astimezone(zone).date())


async def _advance(
    db: AsyncSession, provider: VaultBilling, row: Subscription, practices: Sequence[Practice], *, paid: bool
) -> None:
    payment = PAYMENT_SUCCEEDED if paid else None
    if row.cancel_at_period_end:
        await _forget(provider, row.subscription_id)
        await _apply(db, row, practices, period_end=row.current_period_end, status="canceled", payment=payment)
        return
    zone = ORGANIZATION_ZONE if row.organization_id is not None else zone_named(practices[0].time_zone)
    ended = row.current_period_end or utcnow()
    await _apply(db, row, practices, period_end=next_period_end(ended, zone), status="active", payment=payment)


async def _forget(provider: VaultBilling, payment_token: str) -> None:
    try:
        await provider.forget(payment_token)
    except BillingUnavailable:
        logger.warning("a saved PayPal account was not removed; it is no longer charged")


async def _apply(
    db: AsyncSession,
    row: Subscription,
    practices: Sequence[Practice],
    *,
    period_end: datetime | None,
    status: str,
    payment: str | None,
) -> None:
    tiers = tuple(dict.fromkeys(practice.service_tier for practice in practices))
    state = ProcessorSubscription(
        subscription_id=row.subscription_id,
        customer_id=row.customer_id,
        practice_id=row.practice_id,
        organization_id=row.organization_id,
        status=status,
        current_period_end=period_end,
        cancel_at_period_end=row.cancel_at_period_end and status != "canceled",
        chart_tiers=tiers,
    )
    await write_subscription(db, PAYPAL, state, payment=payment, now=utcnow())


async def receive_paypal_webhook(
    db: AsyncSession, provider: BillingProvider, body: bytes, headers: Mapping[str, str]
) -> None:
    event = await provider.read_event(body, headers)
    if not await first_delivery(db, provider.name, event):
        return
    if event.kind == TOKEN_DELETED and event.subscription_id:
        await _token_removed(db, event.subscription_id)
    elif event.kind in CAPTURE_EVENTS and event.charge_id and event.payment:
        await _capture_settled(db, event.charge_id, EVENT_OUTCOMES[event.payment], event.kind)
    await db.commit()


async def _token_removed(db: AsyncSession, payment_token: str) -> None:
    row = await db.scalar(
        select(Subscription)
        .where(Subscription.provider == PAYPAL, Subscription.subscription_id == payment_token)
        .with_for_update()
    )
    if row is None or row.status not in LIVE_STATUSES:
        return
    practices = await _paying(db, row)
    await _apply(db, row, practices, period_end=row.current_period_end, status="canceled", payment=None)


async def _capture_settled(db: AsyncSession, charge_id: str, outcome: str, kind: str) -> None:
    charge = await db.get(PayPalCharge, charge_id)
    if charge is None:
        logger.warning("a PayPal capture names no known charge")
        return
    await _hold_charge(db, charge.id)
    attempts = await _attempts(db, charge.id)
    last = attempts[-1] if attempts else None
    if last is not None and last.outcome not in IN_DOUBT:
        return
    _record(db, charge, WEBHOOK_REQUEST, outcome, order_id=last.order_id if last else None, detail=kind)
