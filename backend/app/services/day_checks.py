from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.em_benchmarks import default_em_benchmarks
from app.core.calendar import day_range, today_in
from app.core.deps import Actor
from app.core.errors import NotFound
from app.core.plurals import counted
from app.models import VOIDED, Analysis, Note, Provider
from app.services.audit_guard import in_scope, outside_audits
from app.services.audit_log import record_access
from app.services.day_rules import DayVisit, Shares, benchmark_shares, level_families, repeat_visits
from app.services.review_actions import note_for
from app.services.shared_passages import NotePassages, cloned_pairs, note_passage_words
from app.services.visit_levels import is_leveled, visit_codes

__all__ = [
    "ADMISSION_SAME_DAY",
    "CLONED_TEXT",
    "HIGH_LEVEL_SHARE",
    "TIME_OVER_DAY",
    "VISIT_SAME_DAY",
    "DayNote",
    "day_flags",
    "day_summary",
    "flagged_days",
    "note_day",
    "provider_day",
]

PLAUSIBLE_DAY_MINUTES = 16 * 60
DEFAULT_RANGE_DAYS = 30
MAX_RANGE_DAYS = 92
TIME_OVER_DAY = "time_over_day"
CLONED_TEXT = "cloned_text"
HIGH_LEVEL_SHARE = "high_level_share"
ADMISSION_SAME_DAY = "admission_same_day"
VISIT_SAME_DAY = "visit_same_day"
REPEAT_FLAGS = (ADMISSION_SAME_DAY, VISIT_SAME_DAY)


@dataclass(frozen=True)
class DayNote:
    id: str
    patient_name: str | None
    status: str
    lane: str | None
    em_code: str | None
    minutes: int | None


def day_flags(
    total_minutes: int, duplicates: int, families: Sequence[Mapping[str, Any]], repeats: Sequence[Mapping[str, str]]
) -> list[str]:
    flags = []
    if total_minutes > PLAUSIBLE_DAY_MINUTES:
        flags.append(TIME_OVER_DAY)
    if duplicates:
        flags.append(CLONED_TEXT)
    if any(family["flagged"] for family in families):
        flags.append(HIGH_LEVEL_SHARE)
    rules = {repeat["rule"] for repeat in repeats}
    return flags + [rule for rule in REPEAT_FLAGS if rule in rules]


def day_summary(
    notes: Sequence[DayNote],
    passages: Mapping[str, NotePassages],
    *,
    shares: Shares | None = None,
    repeats: Sequence[Mapping[str, str]] = (),
) -> dict[str, Any]:
    timed = [note.minutes for note in notes if note.minutes is not None]
    leveled = [note.em_code for note in notes if note.em_code and is_leveled(note.em_code)]
    families = level_families((note.em_code for note in notes), shares)
    counts: dict[str, int] = {}
    for note in notes:
        if note.em_code:
            counts[note.em_code] = counts.get(note.em_code, 0) + 1
    compared, duplicates = cloned_pairs(passages)
    return {
        "notes": [asdict(note) for note in notes],
        "total_minutes": sum(timed),
        "timed_notes": len(timed),
        "visits": len(leveled),
        "levels": [{"code": code, "count": count} for code, count in sorted(counts.items())],
        "level_families": families,
        "repeat_visits": list(repeats),
        "compared": compared,
        "duplicates": duplicates,
        "flags": day_flags(sum(timed), len(duplicates), families, repeats),
    }


async def provider_day(
    db: AsyncSession, practice_id: str, provider_id: str, service_date: date, *, project_id: str | None = None
) -> dict[str, Any]:
    provider = await db.get(Provider, provider_id)
    if provider is None or provider.practice_id != practice_id:
        raise NotFound("provider not found")
    day = (Note.provider_id == provider_id, Note.service_date == service_date, in_scope(project_id))
    rows = await _day_rows(db, practice_id, *day)
    return {
        "provider": {"id": provider.id, "name": provider.name},
        "service_date": service_date.isoformat(),
        **await _summary(db, rows, service_date, provider.specialty),
    }


async def note_day(db: AsyncSession, actor: Actor, note_id: str) -> dict[str, Any]:
    note = await note_for(db, actor, note_id)
    day = await provider_day(db, actor.practice_id, note.provider_id, note.service_date, project_id=note.project_id)
    seen = [other["id"] for other in day["notes"]]
    record_access(db, actor, "opened provider day", note_id=note.id, detail=counted(len(seen), "note"), seen=seen)
    await db.commit()
    return {"note_id": note.id, **day}


async def flagged_days(db: AsyncSession, actor: Actor, start: date | None, end: date | None) -> dict[str, Any]:
    start, end = day_range(start, end, today_in(actor.zone), default_days=DEFAULT_RANGE_DAYS, max_days=MAX_RANGE_DAYS)
    window = (Note.service_date >= start, Note.service_date <= end, outside_audits())
    rows = await _day_rows(db, actor.practice_id, *window)
    groups: dict[tuple[str, date], list[tuple[Any, ...]]] = {}
    for row in rows:
        groups.setdefault((row.provider_id, row.service_date), []).append(row)
    named = select(Provider.id, Provider.name, Provider.specialty).where(Provider.practice_id == actor.practice_id)
    providers = {row.id: row for row in (await db.execute(named)).all()}
    days = []
    for (provider_id, service_date), members in groups.items():
        known = providers.get(provider_id)
        summary = await _summary(db, members, service_date, known.specialty if known else None)
        if summary["flags"]:
            provider = {"id": provider_id, "name": known.name if known else ""}
            days.append({"provider": provider, "service_date": service_date.isoformat(), **summary})
    detail = f"{len(days)} flagged days from {start} to {end}"
    seen = [note["id"] for day in days for note in day["notes"]]
    record_access(db, actor, "listed provider days", detail=detail, seen=seen)
    await db.commit()
    days.sort(key=lambda day: (day["service_date"], day["provider"]["name"]), reverse=True)
    return {"from": start.isoformat(), "to": end.isoformat(), "days": days}


async def _day_rows(db: AsyncSession, practice_id: str, *conditions: ColumnElement[bool]) -> list[Any]:
    query = (
        select(
            Note.id,
            Note.provider_id,
            Note.service_date,
            Note.patient_name,
            Note.patient_birth_date,
            Note.place_code,
            Note.status,
            Note.lane,
            Analysis.report["em"].label("em"),
        )
        .outerjoin(Analysis, Analysis.id == Note.current_analysis_id)
        .where(Note.practice_id == practice_id, Note.status != VOIDED, *conditions)
        .order_by(Note.service_date, Note.created_at, Note.id)
    )
    return list((await db.execute(query)).all())


async def _summary(db: AsyncSession, rows: Sequence[Any], service_date: date, specialty: str | None) -> dict[str, Any]:
    codes = await visit_codes(db, [row.id for row in rows])
    notes = [
        DayNote(row.id, row.patient_name, row.status, row.lane, codes.get(row.id), _minutes(row.em)) for row in rows
    ]
    visits = [
        DayVisit(row.id, codes.get(row.id), row.place_code, row.provider_id, row.patient_name, row.patient_birth_date)
        for row in rows
    ]
    passages = await note_passage_words(db, [note.id for note in notes])
    shares = benchmark_shares(default_em_benchmarks(), specialty)
    return day_summary(notes, passages, shares=shares, repeats=repeat_visits(visits, service_date))


def _minutes(em: Any) -> int | None:
    value = em.get("time_minutes") if isinstance(em, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
