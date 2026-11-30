from __future__ import annotations

import logging
from collections.abc import Mapping

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider, BillingUnavailable, ChartPrice, ChartRead
from app.models import (
    CHART_SEND_DETAIL_LENGTH,
    CHART_SEND_OUTCOMES,
    METERED_PROCESSORS,
    Analysis,
    ChartUsage,
    ChartUsageSend,
    Note,
    Practice,
    Subscription,
    new_id,
)
from app.services.plan_limits import governing_subscription, is_live
from app.services.service_tiers import READ_STATUSES, chart_price

__all__ = [
    "MAX_FAILED_SENDS",
    "NOT_PAYING",
    "NO_PROCESSOR",
    "REPORT_BATCH",
    "UNANSWERED",
    "record_chart_read",
    "report_chart_reads",
    "usage_identifier",
]

logger = logging.getLogger("bodha.billing")
REPORT_BATCH = 200
MAX_FAILED_SENDS = 10
SENT, FAILED, SKIPPED = CHART_SEND_OUTCOMES
NOT_PAYING = "no live subscription pays for this practice"
NO_PROCESSOR = "the payment service of the subscription is not set up"
UNANSWERED = "the payment service did not answer"
Covered = set[tuple[str, ChartPrice]]


def usage_identifier(note_id: str) -> str:
    return f"chart-{note_id}"


async def record_chart_read(db: AsyncSession, note: Note, practice: Practice, analysis: Analysis) -> bool:
    subscription = await governing_subscription(db, practice)
    if subscription is None or not is_live(subscription) or analysis.finished_at is None:
        return False
    earlier = await db.scalar(
        select(func.count())
        .select_from(Analysis)
        .where(Analysis.note_id == note.id, Analysis.id != analysis.id, Analysis.status.in_(READ_STATUSES))
    )
    if earlier:
        return False
    price = chart_price(practice)
    statement = (
        insert(ChartUsage)
        .values(
            id=new_id(),
            practice_id=practice.id,
            note_id=note.id,
            tier=price.tier,
            rate_cents=price.rate_cents,
            standard_rate=price.standard,
            read_at=analysis.finished_at,
            processor=subscription.provider,
        )
        .on_conflict_do_nothing(index_elements=["note_id"])
        .returning(ChartUsage.id)
    )
    return await db.scalar(statement) is not None


async def report_chart_reads(
    db: AsyncSession, providers: Mapping[str, BillingProvider], *, batch: int = REPORT_BATCH
) -> int:
    covered: Covered = set()
    sent = 0
    for usage in await _pending(db, batch):
        if await _report(db, providers, usage, covered) == SENT:
            sent += 1
    return sent


async def _pending(db: AsyncSession, batch: int) -> list[ChartUsage]:
    finished = select(ChartUsageSend.usage_id).where(ChartUsageSend.outcome.in_((SENT, SKIPPED)))
    given_up = (
        select(ChartUsageSend.usage_id)
        .where(ChartUsageSend.outcome == FAILED)
        .group_by(ChartUsageSend.usage_id)
        .having(func.count() >= MAX_FAILED_SENDS)
    )
    query = (
        select(ChartUsage)
        .where(
            ChartUsage.processor.in_(METERED_PROCESSORS),
            ChartUsage.id.not_in(finished),
            ChartUsage.id.not_in(given_up),
        )
        .order_by(ChartUsage.read_at, ChartUsage.id)
        .limit(batch)
    )
    return list((await db.scalars(query)).all())


async def _report(
    db: AsyncSession, providers: Mapping[str, BillingProvider], usage: ChartUsage, covered: Covered
) -> str:
    subscription = await governing_subscription(db, await db.get_one(Practice, usage.practice_id))
    if subscription is None or not is_live(subscription) or not subscription.customer_id:
        return await _record(db, usage, SKIPPED, NOT_PAYING)
    provider = providers.get(subscription.provider)
    if provider is None:
        return await _record(db, usage, FAILED, NO_PROCESSOR)
    try:
        await _send(provider, subscription, usage, covered)
    except BillingUnavailable:
        logger.warning("a chart read was not reported yet; retrying later")
        return await _record(db, usage, FAILED, UNANSWERED)
    return await _record(db, usage, SENT, None)


async def _send(provider: BillingProvider, subscription: Subscription, usage: ChartUsage, covered: Covered) -> None:
    price = ChartPrice(usage.tier, usage.rate_cents, usage.standard_rate)
    if (subscription.subscription_id, price) not in covered:
        await provider.cover_price(subscription.subscription_id, price)
        covered.add((subscription.subscription_id, price))
    read = ChartRead(usage_identifier(usage.note_id), subscription.customer_id or "", price, usage.read_at)
    await provider.report_read(read)


async def _record(db: AsyncSession, usage: ChartUsage, outcome: str, detail: str | None) -> str:
    db.add(
        ChartUsageSend(
            practice_id=usage.practice_id,
            usage_id=usage.id,
            outcome=outcome,
            detail=detail[:CHART_SEND_DETAIL_LENGTH] if detail else None,
        )
    )
    await db.commit()
    return outcome
