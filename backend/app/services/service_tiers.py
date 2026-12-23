from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import ChartPrice
from app.core.calendar import day_bounds, month_bounds, month_of, today_in, zone_named
from app.core.deps import Actor
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import CLOSED_STATUSES, DEFAULT_CHECKS, MAX_CHART_RATE_CENTS, Analysis, ChartUsage, Note, Practice
from app.models.service_tiers import PRACTICE_TIERS, TIER_RATES_CENTS
from app.services.audit_log import record_activity
from app.services.source_links import uncharged_notes

__all__ = [
    "ASKING_TIERS",
    "OFFERED_TIERS",
    "QUERIES_REFUSED",
    "READ_STATUSES",
    "TIER_CHANGED",
    "TIER_CHOSEN",
    "TIER_CHECKS",
    "TIER_NOT_OFFERED",
    "TIER_RATES_CENTS",
    "MonthCharts",
    "adopt_tier",
    "asks_providers",
    "chart_price",
    "chart_rate_cents",
    "check_tiers",
    "checks_in_tier",
    "entitled_checks",
    "entitlement_view",
    "is_enterprise",
    "month_charts",
    "refuse_out_of_tier",
    "refuse_provider_query",
    "refuse_unoffered_tier",
    "service_view",
    "set_service_tier",
    "tier_catalog",
]

CODING, COMPLETE = PRACTICE_TIERS
TIER_CHECKS: Mapping[str, frozenset[str]] = {
    CODING: frozenset({"em", "icd", "audit"}),
    COMPLETE: frozenset(DEFAULT_CHECKS),
}
OFFERED_TIERS = (COMPLETE,)
ASKING_TIERS = frozenset({COMPLETE})
READ_STATUSES = ("succeeded", "superseded")
TIER_CHANGED = "service tier changed"
TIER_CHOSEN = "service tier chosen"
QUERIES_REFUSED = "this practice's service tier does not include feedback for providers"
TIER_NOT_OFFERED = "this tier is no longer offered; only a practice already on it can keep it"
CLOSED_PRACTICE = "a closed practice cannot be changed"


@dataclass(frozen=True)
class MonthCharts:
    charts: int
    recorded: int
    recorded_cents: int

    def amount_cents(self, rate_cents: int) -> int:
        return self.recorded_cents + (self.charts - self.recorded) * rate_cents


def entitled_checks(tier: str) -> frozenset[str]:
    return TIER_CHECKS.get(tier, frozenset())


def check_tiers() -> dict[str, str]:
    return {check: next(tier for tier in PRACTICE_TIERS if check in TIER_CHECKS[tier]) for check in DEFAULT_CHECKS}


def checks_in_tier(practice: Practice) -> dict[str, bool]:
    allowed = entitled_checks(practice.service_tier)
    return {key: on and key in allowed for key, on in {**DEFAULT_CHECKS, **practice.checks}.items()}


def entitlement_view(practice: Practice) -> dict[str, Any]:
    allowed = entitled_checks(practice.service_tier)
    return {"entitled_checks": {key: key in allowed for key in DEFAULT_CHECKS}, "check_tiers": check_tiers()}


def asks_providers(practice: Practice) -> bool:
    return practice.service_tier in ASKING_TIERS


def refuse_provider_query(practice: Practice) -> None:
    if not asks_providers(practice):
        raise Forbidden(QUERIES_REFUSED)


def refuse_unoffered_tier(practice: Practice, tier: str) -> None:
    if tier not in OFFERED_TIERS and tier != practice.service_tier:
        raise Conflict(TIER_NOT_OFFERED)


def is_enterprise(practice: Practice) -> bool:
    return practice.service_tier == COMPLETE and practice.chart_rate_cents is not None


def refuse_out_of_tier(practice: Practice, checks: Mapping[str, bool]) -> None:
    allowed = entitled_checks(practice.service_tier)
    outside = [key for key, on in checks.items() if on and key not in allowed]
    if outside:
        raise Forbidden(f"the {practice.service_tier} service tier does not include: {', '.join(outside)}")


def chart_rate_cents(practice: Practice) -> int:
    custom = practice.chart_rate_cents
    return custom if custom is not None else TIER_RATES_CENTS[practice.service_tier]


def chart_price(practice: Practice, tier: str | None = None) -> ChartPrice:
    chosen = tier or practice.service_tier
    custom = practice.chart_rate_cents if chosen == practice.service_tier else None
    rate = TIER_RATES_CENTS[chosen] if custom is None else custom
    return ChartPrice(chosen, rate, standard=rate == TIER_RATES_CENTS[chosen])


def tier_catalog() -> list[dict[str, Any]]:
    return [
        {
            "tier": tier,
            "rate_cents": TIER_RATES_CENTS[tier],
            "checks": sorted(TIER_CHECKS[tier]),
            "asks_providers": tier in ASKING_TIERS,
        }
        for tier in OFFERED_TIERS
    ]


async def set_service_tier(
    db: AsyncSession, actor: Actor, practice_id: str, *, tier: str, rate_cents: int | None
) -> Practice:
    if tier not in PRACTICE_TIERS:
        raise Invalid(f"{tier} is not a service tier")
    if rate_cents is not None and not 0 <= rate_cents <= MAX_CHART_RATE_CENTS:
        raise Invalid(f"a rate per chart is 0 to {MAX_CHART_RATE_CENTS} cents")
    practice = await db.get(Practice, practice_id, with_for_update=True)
    if practice is None:
        raise NotFound("practice not found")
    if practice.status in CLOSED_STATUSES:
        raise Conflict(CLOSED_PRACTICE)
    refuse_unoffered_tier(practice, tier)
    adopt_tier(db, actor, practice, tier, rate_cents=rate_cents, action=TIER_CHANGED)
    await db.commit()
    return practice


def adopt_tier(
    db: AsyncSession, actor: Actor | None, practice: Practice, tier: str, *, rate_cents: int | None, action: str
) -> None:
    changes = _tier_changes(practice, tier, rate_cents)
    practice.service_tier, practice.chart_rate_cents = tier, rate_cents
    detail = f"{tier}, {chart_rate_cents(practice)} cents per chart"
    record_activity(db, actor, action, practice_id=practice.id, detail=detail, changes=changes)


async def month_charts(db: AsyncSession, practice_id: str, month: str, zone: ZoneInfo) -> MonthCharts:
    first, after = month_bounds(month)
    start, end = day_bounds(first, zone)[0], day_bounds(after, zone)[0]
    first_reads = (
        select(Analysis.note_id, func.min(Analysis.finished_at).label("read_at"))
        .join(Note, Note.id == Analysis.note_id)
        .where(Note.practice_id == practice_id, Analysis.status.in_(READ_STATUSES), Analysis.finished_at.is_not(None))
        .group_by(Analysis.note_id)
        .subquery()
    )
    counted = (
        select(func.count(), func.count(ChartUsage.id), func.coalesce(func.sum(ChartUsage.rate_cents), 0))
        .select_from(first_reads)
        .outerjoin(ChartUsage, ChartUsage.note_id == first_reads.c.note_id)
        .where(and_(first_reads.c.read_at >= start, first_reads.c.read_at < end))
        .where(first_reads.c.note_id.not_in(uncharged_notes()))
    )
    charts, recorded, recorded_cents = (await db.execute(counted)).one()
    return MonthCharts(charts, recorded, recorded_cents)


async def service_view(db: AsyncSession, practice: Practice) -> dict[str, Any]:
    zone = zone_named(practice.time_zone)
    month = month_of(today_in(zone))
    read = await month_charts(db, practice.id, month, zone)
    rate = chart_rate_cents(practice)
    return {
        "tier": practice.service_tier,
        "rate_cents": rate,
        "default_rate_cents": TIER_RATES_CENTS[practice.service_tier],
        "custom_rate": practice.chart_rate_cents is not None,
        "enterprise": is_enterprise(practice),
        "month": month,
        "charts": read.charts,
        "amount_cents": read.amount_cents(rate),
    }


def _tier_changes(practice: Practice, tier: str, rate_cents: int | None) -> list[dict[str, Any]]:
    pairs = (("service_tier", practice.service_tier, tier), ("chart_rate_cents", practice.chart_rate_cents, rate_cents))
    return [{"field": field, "before": before, "after": after} for field, before, after in pairs if before != after]
