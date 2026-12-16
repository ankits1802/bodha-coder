from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.em import EM_FAMILIES
from app.core.calendar import month_of
from app.models import VOIDED, Note, Suggestion
from app.services.finding import VISIT_KIND
from app.services.remittance_matching import MIN_NAME_TOKENS, name_tokens, same_patient_tokens

__all__ = [
    "ABOVE_MARGIN",
    "FAR_ABOVE_RATIO",
    "MIN_SHARE_VISITS",
    "NO_BASELINE",
    "SEEN_OFTEN_VISITS",
    "SHARE_CODE",
    "SHARE_FAMILY_CODES",
    "CodeShare",
    "OftenSeen",
    "PatientVisit",
    "ShareCount",
    "month_shares",
    "often_seen_view",
    "patient_count",
    "patient_visits",
    "patients_seen_often",
    "provider_shares",
    "share_counts",
    "share_of",
    "share_view",
    "standing_of",
]

SEEN_OFTEN_VISITS = 6
SHARE_CODE = "99310"
SHARE_FAMILY = "nursing_subsequent"
SHARE_FAMILY_CODES = tuple(level.code for family in EM_FAMILIES if family.id == SHARE_FAMILY for level in family.levels)
MIN_SHARE_VISITS = 10
ABOVE_MARGIN = Decimal("0.05")
FAR_ABOVE_RATIO = 2
FEW, IN_RANGE, ABOVE, FAR_ABOVE, NO_BASELINE = "few", "in_range", "above", "far_above", "no_baseline"
TENTHS_OF_A_PERCENT = Decimal(1000)
PatientKey = tuple[frozenset[str], date | None]
NamePart = tuple[str, ...]


@dataclass(frozen=True)
class PatientVisit:
    note_id: str
    provider_id: str
    service_date: date
    patient_name: str | None
    birth_date: date | None


@dataclass(frozen=True)
class OftenSeen:
    provider_id: str
    month: str
    patient_name: str
    visits: tuple[PatientVisit, ...]


@dataclass(frozen=True)
class ShareCount:
    provider_id: str
    month: str
    code: str
    visits: int


@dataclass(frozen=True)
class CodeShare:
    visits: int
    coded: int

    @property
    def share(self) -> float | None:
        return self.coded / self.visits if self.visits else None


def patients_seen_often(visits: Iterable[PatientVisit], *, threshold: int = SEEN_OFTEN_VISITS) -> list[OftenSeen]:
    groups: dict[tuple[str, str], list[PatientVisit]] = {}
    for visit in sorted(visits, key=lambda item: (item.service_date, item.note_id)):
        if visit.patient_name:
            groups.setdefault((visit.provider_id, month_of(visit.service_date)), []).append(visit)
    found = [
        OftenSeen(provider_id, month, patient[0].patient_name or "", tuple(patient))
        for (provider_id, month), members in groups.items()
        for patient in _patients(members)
        if len(patient) >= threshold
    ]
    return sorted(found, key=lambda item: (-len(item.visits), item.month, item.patient_name, item.provider_id))


def patient_count(seen: Iterable[OftenSeen]) -> int:
    by_provider: dict[str, list[PatientVisit]] = {}
    for item in seen:
        by_provider.setdefault(item.provider_id, []).extend(item.visits)
    return sum(len(_patients(visits)) for visits in by_provider.values())


def share_of(counts: Iterable[ShareCount]) -> CodeShare:
    listed = list(counts)
    return CodeShare(
        sum(item.visits for item in listed), sum(item.visits for item in listed if item.code == SHARE_CODE)
    )


def standing_of(own: CodeShare, practice: CodeShare) -> str:
    if own.visits < MIN_SHARE_VISITS:
        return FEW
    if practice.visits < MIN_SHARE_VISITS:
        return NO_BASELINE
    mine, theirs = _tenths(own), _tenths(practice)
    if mine <= theirs + int(ABOVE_MARGIN * TENTHS_OF_A_PERCENT):
        return IN_RANGE
    return FAR_ABOVE if mine >= theirs * FAR_ABOVE_RATIO else ABOVE


def _tenths(share: CodeShare) -> int:
    exact = Decimal(share.coded) * TENTHS_OF_A_PERCENT / Decimal(share.visits)
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


async def share_counts(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[ShareCount]:
    month = func.to_char(Note.service_date, "YYYY-MM")
    rows = await db.execute(
        select(Note.provider_id, month, Suggestion.code_before, func.count())
        .join(Suggestion, Suggestion.analysis_id == Note.current_analysis_id)
        .where(
            Note.status != VOIDED,
            Suggestion.kind == VISIT_KIND,
            Suggestion.code_before.in_(SHARE_FAMILY_CODES),
            *conditions,
        )
        .group_by(Note.provider_id, month, Suggestion.code_before)
    )
    return [ShareCount(provider_id, period, code, count) for provider_id, period, code, count in rows.tuples()]


async def patient_visits(
    db: AsyncSession, *conditions: ColumnElement[bool], threshold: int = SEEN_OFTEN_VISITS
) -> list[PatientVisit]:
    month = func.date_trunc("month", Note.service_date)
    named = (
        select(
            Note.id,
            Note.provider_id,
            Note.service_date,
            Note.patient_name,
            Note.patient_birth_date,
            func.count().over(partition_by=(Note.provider_id, month)).label("in_month"),
        )
        .where(Note.status != VOIDED, Note.patient_name.is_not(None), *conditions)
        .subquery()
    )
    columns = (named.c.id, named.c.provider_id, named.c.service_date, named.c.patient_name, named.c.patient_birth_date)
    rows = await db.execute(select(*columns).where(named.c.in_month >= threshold))
    return [PatientVisit(*row) for row in rows.tuples()]


def share_view(share: CodeShare) -> dict[str, Any]:
    return {"visits": share.visits, "coded": share.coded, "share": share.share}


def month_shares(counts: Iterable[ShareCount]) -> list[dict[str, Any]]:
    months: dict[str, list[ShareCount]] = {}
    for item in counts:
        months.setdefault(item.month, []).append(item)
    return [{"month": month, **share_view(share_of(months[month]))} for month in sorted(months)]


def provider_shares(counts: Sequence[ShareCount], names: Mapping[str, str]) -> list[dict[str, Any]]:
    practice = share_of(counts)
    grouped: dict[str, list[ShareCount]] = {}
    for item in counts:
        grouped.setdefault(item.provider_id, []).append(item)
    rows = [
        {
            "provider_id": provider_id,
            "provider_name": names.get(provider_id, ""),
            **share_view(share_of(own)),
            "standing": standing_of(share_of(own), practice),
            "months": month_shares(own),
        }
        for provider_id, own in grouped.items()
    ]
    return sorted(
        rows, key=lambda row: (-(row["share"] or 0), -row["visits"], row["provider_name"], row["provider_id"])
    )


def often_seen_view(item: OftenSeen, names: Mapping[str, str]) -> dict[str, Any]:
    return {
        "provider_id": item.provider_id,
        "provider_name": names.get(item.provider_id, ""),
        "month": item.month,
        "patient_name": item.patient_name,
        "visits": len(item.visits),
        "notes": [{"id": visit.note_id, "service_date": visit.service_date.isoformat()} for visit in item.visits],
    }


def _patients(visits: Sequence[PatientVisit]) -> list[list[PatientVisit]]:
    patients: list[list[PatientVisit]] = []
    keys: list[PatientKey] = []
    by_part: dict[NamePart, list[int]] = {}
    dated = [visit for visit in visits if visit.birth_date is not None]
    undated = [visit for visit in visits if visit.birth_date is None]
    for visit in [*dated, *undated]:
        key = (name_tokens(visit.patient_name or ""), visit.birth_date)
        parts = _name_parts(key[0])
        found = _group_for(key, [index for index in _candidates(parts, by_part) if _same(keys[index], key)], keys)
        if found is not None:
            patients[found].append(visit)
            continue
        for part in parts:
            by_part.setdefault(part, []).append(len(patients))
        patients.append([visit])
        keys.append(key)
    return [sorted(patient, key=lambda visit: (visit.service_date, visit.note_id)) for patient in patients]


def _group_for(key: PatientKey, matches: list[int], keys: Sequence[PatientKey]) -> int | None:
    if key[1] is not None:
        return matches[0] if matches else None
    dated = [index for index in matches if keys[index][1] is not None]
    if len(dated) == 1:
        return dated[0]
    return next((index for index in matches if keys[index][1] is None), None)


def _candidates(parts: list[NamePart], by_part: Mapping[NamePart, list[int]]) -> list[int]:
    return sorted({index for part in parts for index in by_part.get(part, ())})


def _name_parts(tokens: frozenset[str]) -> list[NamePart]:
    return list(combinations(sorted(tokens), MIN_NAME_TOKENS))


def _same(first: PatientKey, second: PatientKey) -> bool:
    return same_patient_tokens(first[0], first[1], second[0], second[1])
