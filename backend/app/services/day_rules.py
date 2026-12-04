from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from typing import Any

from app.codes.billing_codes import Code
from app.codes.em import em_position
from app.codes.em_benchmarks import BENCHMARK_FAMILIES, EmBenchmarks, benchmark_family
from app.codes.nursing_stays import EarlierVisit
from app.codes.same_day import same_day_flags
from app.services.em_mix import POINTS_LIMIT
from app.services.remittance_matching import same_person
from app.services.visit_levels import TOP_LEVELS

__all__ = [
    "HIGH_LEVEL_MARGIN",
    "HIGH_LEVEL_MIN_VISITS",
    "DayVisit",
    "Shares",
    "benchmark_shares",
    "level_families",
    "repeat_visits",
]

HIGH_LEVEL_MIN_VISITS = 5
HIGH_LEVEL_MARGIN = POINTS_LIMIT / 100
SHARE_DECIMALS = 4
Shares = Callable[[str], Mapping[str, float] | None]


@dataclass(frozen=True, slots=True)
class DayVisit:
    id: str
    code: str | None
    place_code: str
    provider_id: str
    patient_name: str | None
    birth_date: date | None


def benchmark_shares(benchmarks: EmBenchmarks, specialty_text: str | None) -> Shares:
    specialty = benchmarks.specialty_for(specialty_text)
    if specialty is None:
        return benchmarks.national_shares
    return lambda family_id: benchmarks.shares(specialty, family_id)


def level_families(codes: Iterable[str | None], shares: Shares | None) -> list[dict[str, Any]]:
    counts: dict[str, dict[str, int]] = {}
    for code in codes:
        position = em_position(code) if code else None
        if position is not None and position[0].id in BENCHMARK_FAMILIES:
            levels = counts.setdefault(position[0].id, {})
            level = position[0].levels[position[1]].code
            levels[level] = levels.get(level, 0) + 1
    present = [family_id for family_id in BENCHMARK_FAMILIES if family_id in counts]
    return [_family_row(family_id, counts[family_id], shares) for family_id in present]


def repeat_visits(visits: Sequence[DayVisit], service_date: date) -> list[dict[str, str]]:
    found = []
    for first, second in combinations([visit for visit in visits if visit.code], 2):
        if not _same_patient(first, second):
            continue
        earlier = EarlierVisit(service_date, second.place_code, second.code or "", None, second.provider_id)
        flags = same_day_flags(
            (Code(first.code or "", "CPT"),),
            first.place_code,
            service_date,
            (earlier,),
            provider=first.provider_id,
            specialty=None,
        )
        found += [{"first": first.id, "second": second.id, "rule": flag.rule} for flag in flags]
    return found


def _family_row(family_id: str, counts: Mapping[str, int], shares: Shares | None) -> dict[str, Any]:
    family = benchmark_family(family_id)
    top = {level.code for level in family.levels[-TOP_LEVELS:]}
    visits = sum(counts.values())
    high = sum(count for code, count in counts.items() if code in top)
    expected = shares(family_id) if shares is not None else None
    benchmark = sum(expected[code] for code in top) if expected is not None else None
    share = high / visits
    flagged = benchmark is not None and visits >= HIGH_LEVEL_MIN_VISITS and share > benchmark + HIGH_LEVEL_MARGIN
    return {
        "family": family_id,
        "label": family.label,
        "visits": visits,
        "high_level_visits": high,
        "share": round(share, SHARE_DECIMALS),
        "benchmark": round(benchmark, SHARE_DECIMALS) if benchmark is not None else None,
        "flagged": flagged,
    }


def _same_patient(first: DayVisit, second: DayVisit) -> bool:
    if not first.patient_name or not second.patient_name:
        return False
    if first.birth_date and second.birth_date and first.birth_date != second.birth_date:
        return False
    return same_person(first.patient_name, second.patient_name)
