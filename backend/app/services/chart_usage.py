from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider, BillingUnavailable, ChartPrice, ChartRead, PriceNotReady
from app.core.calendar import zone_named
from app.core.db import exclusive_job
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
from app.services.plan_limits import is_live, paying_subscription
from app.services.service_tiers import READ_STATUSES, TIER_RATES_CENTS, chart_price

__all__ = [
    "MAX_FAILED_SENDS",
    "NOT_PAYING",
    "NO_PROCESSOR",
    "REPORT_BATCH",
    "REPORT_LOCK",
    "RETIRED_RATE",
    "RUN_REPORTED",
    "UNANSWERED",
    "WAITING",
    "record_chart_read",
    "report_chart_reads",
    "usage_identifier",
]

logger = logging.getLogger("bodha.billing")
REPORT_BATCH = 200
REPORT_LOCK = "chart reads to the payment service"
MAX_FAILED_SENDS = 10
SENT, FAILED, SKIPPED = CHART_SEND_OUTCOMES
WAITING = "waiting"
RUN_OUTCOMES = (SENT, FAILED, SKIPPED, WAITING)
RUN_REPORTED = "chart reads reported"
NOT_PAYING = "no live subscription pays for this practice"
NO_PROCESSOR = "the payment service of the subscription is not set up"
UNANSWERED = "the payment service did not answer"
RETIRED_RATE = "the listed price of this chart's rate now bills another rate"
PriceKey = tuple[str, ChartPrice]


@dataclass
class _Run:
    covered: set[PriceKey] = field(default_factory=set)
    waiting: set[PriceKey] = field(default_factory=set)
    outcomes: Counter[str] = field(default_factory=Counter)

    def attempted(self) -> int:
        return self.outcomes.total() - self.outcomes[WAITING]


def usage_identifier(note_id: str) -> str:
    return f"chart-{note_id}"


def _practice_day(practice: Practice, moment: datetime) -> date:
    return moment.astimezone(zone_named(practice.time_zone)).date()


async def record_chart_read(db: AsyncSession, note: Note, practice: Practice, analysis: Analysis) -> bool:
    if analysis.finished_at is None:
        return False
    subscription = await paying_subscription(db, practice, on=_practice_day(practice, analysis.finished_at))
    if subscription is None or not is_live(subscription):
        return False
    earlier = await db.scalar(
        select(func.count())
        .select_from(Analysis)
        .where(
            Analysis.note_id == note.id,
            Analysis.id != analysis.id,
            Analysis.status.in_(READ_STATUSES),
            Analysis.finished_at.is_not(None),
        )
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
    async with exclusive_job(db, REPORT_LOCK) as held:
        return await _report_pending(db, providers, batch) if held else 0


async def _report_pending(db: AsyncSession, providers: Mapping[str, BillingProvider], batch: int) -> int:
    run = _Run()
    after: ChartUsage | None = None
    while run.attempted() < batch:
        page = await _pending(db, batch, after)
        for usage in page:
            run.outcomes[await _report(db, providers, usage, run)] += 1
        if len(page) < batch:
            break
        after = page[-1]
    await _log_run(db, run)
    return run.outcomes[SENT]


def _unsent() -> list[ColumnElement[bool]]:
    finished = select(ChartUsageSend.usage_id).where(ChartUsageSend.outcome.in_((SENT, SKIPPED)))
    given_up = (
        select(ChartUsageSend.usage_id)
        .where(ChartUsageSend.outcome == FAILED)
        .group_by(ChartUsageSend.usage_id)
        .having(func.count() >= MAX_FAILED_SENDS)
    )
    return [
        ChartUsage.processor.in_(METERED_PROCESSORS),
        ChartUsage.id.not_in(finished),
        ChartUsage.id.not_in(given_up),
    ]


async def _pending(db: AsyncSession, batch: int, after: ChartUsage | None) -> list[ChartUsage]:
    query = select(ChartUsage).where(*_unsent())
    if after is not None:
        later = and_(ChartUsage.read_at == after.read_at, ChartUsage.id > after.id)
        query = query.where(or_(ChartUsage.read_at > after.read_at, later))
    query = query.order_by(ChartUsage.read_at, ChartUsage.id).limit(batch)
    return list((await db.scalars(query)).all())


async def _report(db: AsyncSession, providers: Mapping[str, BillingProvider], usage: ChartUsage, run: _Run) -> str:
    price = _usage_price(usage)
    if (usage.practice_id, price) in run.waiting:
        return WAITING
    practice = await db.get_one(Practice, usage.practice_id)
    subscription = await paying_subscription(db, practice, on=_practice_day(practice, usage.read_at))
    if subscription is None or not is_live(subscription) or not subscription.customer_id:
        return await _record(db, usage, SKIPPED, NOT_PAYING)
    provider = providers.get(subscription.provider)
    if provider is None:
        return await _record(db, usage, FAILED, NO_PROCESSOR)
    try:
        await _send(provider, subscription, usage, run.covered)
    except PriceNotReady:
        return await _price_not_ready(db, usage, price, run)
    except BillingUnavailable:
        return await _record(db, usage, FAILED, UNANSWERED)
    return await _record(db, usage, SENT, None)


async def _price_not_ready(db: AsyncSession, usage: ChartUsage, price: ChartPrice, run: _Run) -> str:
    if _is_retired_rate(price):
        return await _record(db, usage, FAILED, RETIRED_RATE)
    run.waiting.add((usage.practice_id, price))
    return WAITING


def _is_retired_rate(price: ChartPrice) -> bool:
    listed = TIER_RATES_CENTS.get(price.tier)
    return price.standard and listed is not None and listed != price.rate_cents


def _usage_price(usage: ChartUsage) -> ChartPrice:
    return ChartPrice(usage.tier, usage.rate_cents, usage.standard_rate)


async def _send(
    provider: BillingProvider, subscription: Subscription, usage: ChartUsage, covered: set[PriceKey]
) -> None:
    price = _usage_price(usage)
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


async def _log_run(db: AsyncSession, run: _Run) -> None:
    unsent = await db.scalar(select(func.count()).select_from(ChartUsage).where(*_unsent()))
    fields = {**{outcome: run.outcomes[outcome] for outcome in RUN_OUTCOMES}, "unsent": unsent or 0}
    level = logging.WARNING if run.outcomes[WAITING] or run.outcomes[FAILED] else logging.INFO
    logger.log(level, RUN_REPORTED, extra={"fields": fields})
