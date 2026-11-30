from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import claim_changes
from app.core.calendar import month_bounds
from app.models import QUESTIONS_PURPOSE, VOIDED, AddendumRequest, Note, Provider, Suggestion
from app.services.code_sets import latest_codes_for
from app.services.placement import SETTLED_STATUSES
from app.services.query_governance import ASKED_STATUSES

__all__ = ["EM_OUTCOMES", "PROVIDER_MONTH_COUNTS", "MonthVisit", "provider_month", "provider_month_rows"]

EM_OUTCOMES = {"keep": "matched", "lower": "billed_too_high", "raise": "billed_too_low"}
PROVIDER_MONTH_COUNTS = (
    "notes",
    "matched",
    "billed_too_high",
    "billed_too_low",
    "asked",
    "flagged",
    "straight_to_billing",
)


@dataclass(frozen=True)
class MonthVisit:
    provider_id: str
    provider_name: str
    em_action: str | None
    asked: bool
    flagged: bool
    settled: bool
    changed: bool

    @property
    def straight_to_billing(self) -> bool:
        return self.settled and not (self.changed or self.asked or self.flagged)


async def provider_month(db: AsyncSession, practice_id: str, month: str) -> dict[str, Any]:
    first, after = month_bounds(month)
    visits = await _visits(db, practice_id, first, after)
    return {"month": month, "providers": provider_month_rows(visits)}


def provider_month_rows(visits: Iterable[MonthVisit]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for visit in visits:
        row = rows.setdefault(visit.provider_id, _empty_row(visit))
        for key in _counted(visit):
            row[key] += 1
    return sorted(rows.values(), key=lambda row: (-row["notes"], row["provider_name"], row["provider_id"]))


def _empty_row(visit: MonthVisit) -> dict[str, Any]:
    counts = dict.fromkeys(PROVIDER_MONTH_COUNTS, 0)
    return {"provider_id": visit.provider_id, "provider_name": visit.provider_name, **counts}


def _counted(visit: MonthVisit) -> list[str]:
    marks = {
        "notes": True,
        "asked": visit.asked,
        "flagged": visit.flagged,
        "straight_to_billing": visit.straight_to_billing,
    }
    outcome = EM_OUTCOMES.get(visit.em_action or "")
    return [key for key, counted in marks.items() if counted] + ([outcome] if outcome else [])


async def _visits(db: AsyncSession, practice_id: str, first: date, after: date) -> list[MonthVisit]:
    asked = (
        select(AddendumRequest.id)
        .where(
            AddendumRequest.note_id == Note.id,
            AddendumRequest.purpose == QUESTIONS_PURPOSE,
            AddendumRequest.status.in_(ASKED_STATUSES),
        )
        .exists()
        .label("asked")
    )
    em = (Suggestion.analysis_id == Note.current_analysis_id) & (Suggestion.kind == "em")
    rows = (
        await db.execute(
            select(Note.id, Note.provider_id, Provider.name, Note.status, Note.flagged_by, Suggestion.action, asked)
            .join(Provider, Provider.id == Note.provider_id)
            .outerjoin(Suggestion, em)
            .where(
                Note.practice_id == practice_id,
                Note.status != VOIDED,
                Note.service_date >= first,
                Note.service_date < after,
            )
        )
    ).all()
    settled = [note_id for note_id, _, _, status, *_ in rows if status in SETTLED_STATUSES]
    final, billed = await latest_codes_for(db, "final", settled), await latest_codes_for(db, "billed", settled)
    return [
        MonthVisit(
            provider_id=provider_id,
            provider_name=provider_name,
            em_action=action,
            asked=bool(was_asked),
            flagged=flagged_by is not None,
            settled=status in SETTLED_STATUSES,
            changed=claim_changes(final.get(note_id, ()), billed.get(note_id, ())) > 0,
        )
        for note_id, provider_id, provider_name, status, flagged_by, action, was_asked in rows
    ]
