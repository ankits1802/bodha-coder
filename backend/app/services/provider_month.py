from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.codes.billing_codes import claim_changes
from app.core.calendar import month_bounds
from app.core.errors import NotFound
from app.models import (
    LEVEL_CHANGE_PURPOSE,
    QUESTIONS_PURPOSE,
    VOIDED,
    AddendumRequest,
    Note,
    NoteChange,
    Provider,
    ProviderAttestation,
    Suggestion,
    User,
)
from app.services.audit_guard import outside_audits
from app.services.code_sets import latest_codes_for
from app.services.copied_text_report import copied_text_counts
from app.services.finding import SEVERE_AUDIT, VISIT_KIND
from app.services.placement import SETTLED_STATUSES
from app.services.query_governance import ASKED_STATUSES

__all__ = [
    "EM_OUTCOMES",
    "LEVEL_ANSWER_COUNTS",
    "NO_PROVIDER",
    "PROVIDER_MONTH_COUNTS",
    "MonthVisit",
    "flagged_notes",
    "level_answer_counts",
    "provider_month",
    "provider_month_rows",
]

EM_OUTCOMES = {"keep": "matched", "lower": "billed_too_high", "raise": "billed_too_low"}
NO_PROVIDER = "no such provider in this practice"
FLAG_FIELD = "flag"
PROVIDER_MONTH_COUNTS = (
    "notes",
    "matched",
    "billed_too_high",
    "billed_too_low",
    "asked",
    "flagged",
    "high_risk",
    "straight_to_billing",
    "copied_text",
)
LEVEL_ANSWER_COUNTS = {
    "accept": "accepted_lower",
    "addendum": "added_addendum",
    "approve": "approved_higher",
    "keep": "kept_billed",
}


@dataclass(frozen=True)
class MonthVisit:
    provider_id: str
    provider_name: str
    em_action: str | None
    asked: bool
    flagged: bool
    settled: bool
    changed: bool
    high_risk: bool = False

    @property
    def straight_to_billing(self) -> bool:
        return self.settled and not (self.changed or self.asked or self.flagged)


async def provider_month(db: AsyncSession, practice_id: str, month: str) -> dict[str, Any]:
    first, after = month_bounds(month)
    visits = await _visits(db, practice_id, first, after)
    rows = provider_month_rows(visits)
    copied = await copied_text_counts(db, practice_id, first, after)
    answered = await level_answer_counts(db, practice_id, first, after)
    for row in rows:
        row["copied_text"] = copied.get(row["provider_id"], 0)
        row.update(answered.get(row["provider_id"], _no_answers()))
    return {"month": month, "providers": rows}


async def level_answer_counts(
    db: AsyncSession, practice_id: str, first: date, after: date
) -> dict[str, dict[str, int]]:
    answer = ProviderAttestation.answer
    rows = await db.execute(
        select(ProviderAttestation.provider_id, answer, func.count(func.distinct(ProviderAttestation.note_id)))
        .join(Note, Note.id == ProviderAttestation.note_id)
        .where(
            ProviderAttestation.practice_id == practice_id,
            ProviderAttestation.purpose == LEVEL_CHANGE_PURPOSE,
            answer.in_(list(LEVEL_ANSWER_COUNTS)),
            *_visits_in(practice_id, first, after),
        )
        .group_by(ProviderAttestation.provider_id, answer)
    )
    counts: dict[str, dict[str, int]] = {}
    for provider_id, chosen, count in rows.all():
        counts.setdefault(provider_id, _no_answers())[LEVEL_ANSWER_COUNTS[chosen]] = count
    return counts


def _no_answers() -> dict[str, int]:
    return dict.fromkeys(LEVEL_ANSWER_COUNTS.values(), 0)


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
        "high_risk": visit.high_risk,
        "straight_to_billing": visit.straight_to_billing,
    }
    outcome = EM_OUTCOMES.get(visit.em_action or "")
    return [key for key, counted in marks.items() if counted] + ([outcome] if outcome else [])


async def flagged_notes(db: AsyncSession, practice_id: str, provider_id: str, month: str) -> dict[str, Any]:
    first, after = month_bounds(month)
    provider = await db.scalar(select(Provider).where(Provider.id == provider_id, Provider.practice_id == practice_id))
    if provider is None:
        raise NotFound(NO_PROVIDER)
    rows = await db.execute(
        select(
            Note.id,
            Note.patient_name,
            Note.file_name,
            Note.service_date,
            Note.status,
            Note.lane,
            Note.lane_reason,
            Note.headline,
            User.name,
            _recorded_flag(),
        )
        .outerjoin(User, User.id == Note.flagged_by)
        .where(*_visits_in(practice_id, first, after), Note.provider_id == provider_id, Note.flagged_by.is_not(None))
        .order_by(Note.service_date, Note.id)
    )
    return {
        "month": month,
        "provider_id": provider.id,
        "provider_name": provider.name,
        "items": [_flagged_row(row) for row in rows.all()],
    }


def _flagged_row(row: Any) -> dict[str, Any]:
    note_id, patient, file_name, service_date, status, lane, reason, headline, flagger, flag_reason = row
    return {
        "id": note_id,
        "patient_name": patient,
        "file_name": file_name,
        "service_date": service_date.isoformat(),
        "status": status,
        "lane": lane,
        "lane_reason": reason,
        "headline": headline,
        "flagged_by_name": flagger,
        "flag_reason": flag_reason,
    }


def _recorded_flag() -> Any:
    return (
        select(NoteChange.new_value)
        .where(NoteChange.note_id == Note.id, NoteChange.field == FLAG_FIELD, NoteChange.new_value.is_not(None))
        .order_by(NoteChange.created_at.desc(), NoteChange.id.desc())
        .limit(1)
        .scalar_subquery()
    )


def _visits_in(practice_id: str, first: date, after: date) -> tuple[Any, ...]:
    return (
        Note.practice_id == practice_id,
        Note.status != VOIDED,
        Note.service_date >= first,
        Note.service_date < after,
        outside_audits(),
    )


async def _visits(db: AsyncSession, practice_id: str, first: date, after: date) -> list[MonthVisit]:
    em = (Suggestion.analysis_id == Note.current_analysis_id) & (Suggestion.kind == VISIT_KIND)
    rows = (
        await db.execute(
            select(
                Note.id,
                Note.provider_id,
                Provider.name,
                Note.status,
                Note.flagged_by,
                Suggestion.action,
                _asked(),
                _risky(),
            )
            .join(Provider, Provider.id == Note.provider_id)
            .outerjoin(Suggestion, em)
            .where(*_visits_in(practice_id, first, after))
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
            high_risk=bool(risky),
        )
        for note_id, provider_id, provider_name, status, flagged_by, action, was_asked, risky in rows
    ]


def _asked() -> Any:
    return (
        select(AddendumRequest.id)
        .where(
            AddendumRequest.note_id == Note.id,
            AddendumRequest.purpose == QUESTIONS_PURPOSE,
            AddendumRequest.status.in_(ASKED_STATUSES),
        )
        .exists()
        .label("asked")
    )


def _risky() -> Any:
    risk = aliased(Suggestion)
    return (
        select(risk.id)
        .where(
            risk.analysis_id == Note.current_analysis_id,
            risk.kind == "audit_risk",
            risk.severity.in_(SEVERE_AUDIT),
        )
        .exists()
        .label("high_risk")
    )
