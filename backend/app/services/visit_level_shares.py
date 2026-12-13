from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import month_bounds, month_of, quarter_bounds, quarter_of, today_in
from app.core.deps import Actor
from app.core.errors import Invalid
from app.core.plurals import counted
from app.models import Note, Provider
from app.services.audit_guard import outside_audits
from app.services.audit_log import record_access
from app.services.visit_patterns import (
    SEEN_OFTEN_VISITS,
    SHARE_CODE,
    often_seen_view,
    patient_visits,
    patients_seen_often,
    provider_shares,
    share_counts,
    share_of,
    share_view,
)

__all__ = [
    "MONTH",
    "PERIOD_KINDS",
    "QUARTER",
    "Period",
    "period_for",
    "period_words",
    "provider_names",
    "visit_level_shares",
]

MONTH, QUARTER = "month", "quarter"
PERIOD_KINDS = (MONTH, QUARTER)
LISTED = "listed visit levels by provider"


@dataclass(frozen=True)
class Period:
    kind: str
    value: str
    first: date
    after: date


def period_for(kind: str, value: str | None, today: date) -> Period:
    if kind == QUARTER:
        chosen = value or quarter_of(today)
        return Period(kind, chosen, *quarter_bounds(chosen))
    if kind == MONTH:
        chosen = value or month_of(today)
        return Period(kind, chosen, *month_bounds(chosen))
    raise Invalid(f"{kind} is not a period; choose month or quarter")


def period_words(period: Period) -> str:
    if period.kind == QUARTER:
        year, quarter = period.value.split("-")
        return f"{quarter} {year}"
    return period.first.strftime("%B %Y")


async def provider_names(db: AsyncSession, practice_id: str) -> dict[str, str]:
    rows = await db.execute(select(Provider.id, Provider.name).where(Provider.practice_id == practice_id))
    return dict(rows.tuples().all())


async def visit_level_shares(db: AsyncSession, actor: Actor, kind: str, value: str | None) -> dict[str, Any]:
    period = period_for(kind, value, today_in(actor.zone))
    regular = (
        Note.practice_id == actor.practice_id,
        outside_audits(),
        Note.service_date >= period.first,
        Note.service_date < period.after,
    )
    counts = await share_counts(db, *regular)
    seen = patients_seen_often(await patient_visits(db, *regular))
    names = await provider_names(db, actor.practice_id)
    seen_words = counted(len(seen), "patient seen often", "patients seen often")
    record_access(db, actor, LISTED, detail=f"{period_words(period)}: {seen_words}")
    await db.commit()
    return {
        "period": period.kind,
        "value": period.value,
        "code": SHARE_CODE,
        "threshold": SEEN_OFTEN_VISITS,
        "practice": share_view(share_of(counts)),
        "providers": provider_shares(counts, names),
        "seen_often": [often_seen_view(item, names) for item in seen],
    }
