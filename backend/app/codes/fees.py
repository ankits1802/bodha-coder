from __future__ import annotations

import csv
import gzip
import io
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from app.codes.artefacts import read_manifest, verified_bytes
from app.codes.billing_codes import Code
from app.codes.em import codes_of_families
from app.codes.modifiers import ACO_COMPLEXITY_MODIFIER, COMPLEXITY_MODIFIER, MODIFIER_CODES, MODIFIERS_FROM

__all__ = [
    "CALENDAR_YEARS",
    "COMPLEXITY_SHARES",
    "FACILITY_PLACES",
    "NON_FACILITY_PLACES",
    "PAYABLE_STATUSES",
    "PRICE_ADJUSTING_MODIFIERS",
    "ClaimEstimate",
    "EarlierFactor",
    "FeeDataCorrupt",
    "FeeSchedule",
    "LineEstimate",
    "RateSetting",
    "RelativeValues",
    "SAME_DAY_REDUCTION",
    "SAME_DAY_REDUCTION_FROM",
    "UNDATED_YEAR",
    "ZERO_DAY_GLOBAL",
    "closest_fee_schedule",
    "conversion_factor_changes",
    "fee_schedule_for",
    "pays_more",
    "load_fee_schedule",
    "rate_setting_for",
]

DATA_DIR = Path(__file__).resolve().parent / "data"
CALENDAR_YEARS = ("2023", "2024", "2025", "2026", "2027")
UNDATED_YEAR = "2026"
SAME_DAY_REDUCTION_FROM = 2027
SAME_DAY_REDUCTION = Decimal("0.80")
ZERO_DAY_GLOBAL = "000"
OFFICE_VISITS = codes_of_families("office_new", "office_established")
COMPLEXITY_SHARES = MappingProxyType({COMPLEXITY_MODIFIER: Decimal("0.16"), ACO_COMPLEXITY_MODIFIER: Decimal("0.32")})
COMPLEXITY_CODES = MODIFIER_CODES[COMPLEXITY_MODIFIER]
COMPLEXITY_FROM = MODIFIERS_FROM[COMPLEXITY_MODIFIER].year
PAYABLE_STATUSES = frozenset({"A", "R", "T"})
PRICE_ADJUSTING_MODIFIERS = frozenset({"26", "TC", "53", "50", "51", "62", "66", "80", "81", "82", "AS"})
FACILITY_PLACES = frozenset(
    {"02", "19", "21", "22", "23", "24", "26", "31", "34", "41", "42", "51", "52", "53", "56", "61"}
)
NON_FACILITY_PLACES = frozenset(
    {
        *("01", "03", "04", "09", "10", "11", "12", "13", "14", "15", "16", "17", "20", "25", "27"),
        *("32", "33", "49", "50", "54", "55", "57", "58", "60", "62", "65", "71", "72", "81", "99"),
    }
)
CENT = Decimal("0.01")
RateSetting = Literal["facility", "non_facility"]


class FeeDataCorrupt(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class RelativeValues:
    code: str
    status: str
    work: Decimal
    pe_non_facility: Decimal
    pe_facility: Decimal
    malpractice: Decimal
    global_days: str

    def total(self, setting: RateSetting) -> Decimal:
        practice_expense = self.pe_facility if setting == "facility" else self.pe_non_facility
        return self.work + practice_expense + self.malpractice

    def is_payable(self) -> bool:
        return self.status in PAYABLE_STATUSES and (self.total("facility") > 0 or self.total("non_facility") > 0)


@dataclass(frozen=True, slots=True)
class EarlierFactor:
    release: str
    conversion_factor: Decimal
    through: date


@dataclass(frozen=True, slots=True)
class LineEstimate:
    code: Code
    amount: Decimal | None


@dataclass(frozen=True, slots=True)
class ClaimEstimate:
    release: str
    setting: RateSetting
    lines: tuple[LineEstimate, ...]
    same_day_reduction: bool = False

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines if line.amount is not None), Decimal("0.00"))

    @property
    def unpriced(self) -> tuple[str, ...]:
        return tuple(line.code.label() for line in self.lines if line.amount is None)


class FeeSchedule:
    def __init__(
        self,
        release: str,
        conversion_factor: Decimal,
        values: Mapping[str, RelativeValues],
        *,
        calendar_year: int,
        earlier: EarlierFactor | None = None,
    ) -> None:
        self.release = release
        self.conversion_factor = conversion_factor
        self.calendar_year = calendar_year
        self.earlier = earlier
        self._values = values

    def on(self, service_date: date) -> FeeSchedule:
        if self.earlier is None or service_date > self.earlier.through:
            return self
        earlier = self.earlier
        return FeeSchedule(earlier.release, earlier.conversion_factor, self._values, calendar_year=self.calendar_year)

    def relative_values(self, code: str) -> RelativeValues | None:
        return self._values.get(code.strip().upper())

    def unit_amount(self, code: str, setting: RateSetting) -> Decimal | None:
        values = self.relative_values(code)
        if values is None or not values.is_payable():
            return None
        return _cents(values.total(setting) * self.conversion_factor)

    def line(self, code: Code, setting: RateSetting) -> LineEstimate:
        values = self.relative_values(code.code)
        if set(code.modifiers) & PRICE_ADJUSTING_MODIFIERS or values is None or not values.is_payable():
            return LineEstimate(code, None)
        total = values.total(setting) * (1 + self._complexity_share(code))
        return LineEstimate(code, _cents(total * self.conversion_factor) * code.units)

    def is_zero_day_global(self, code: str) -> bool:
        values = self.relative_values(code)
        return values is not None and values.global_days == ZERO_DAY_GLOBAL

    def estimate(self, codes: Iterable[Code], setting: RateSetting) -> ClaimEstimate:
        lines = tuple(self.line(code, setting) for code in codes if code.type == "CPT")
        paired = self._same_day_pair(lines)
        if not paired:
            return ClaimEstimate(self.release, setting, lines)
        return ClaimEstimate(self.release, setting, _reduced(lines, paired), same_day_reduction=True)

    def _complexity_share(self, code: Code) -> Decimal:
        if self.calendar_year < COMPLEXITY_FROM or code.code not in COMPLEXITY_CODES:
            return Decimal("0")
        return max((COMPLEXITY_SHARES.get(modifier, Decimal("0")) for modifier in code.modifiers), default=Decimal("0"))

    def _same_day_pair(self, lines: tuple[LineEstimate, ...]) -> frozenset[int]:
        priced = [(index, line.code.code) for index, line in enumerate(lines) if line.amount is not None]
        visits = {index for index, code in priced if code in OFFICE_VISITS}
        minor = {index for index, code in priced if self.is_zero_day_global(code)}
        if self.calendar_year < SAME_DAY_REDUCTION_FROM or not visits or not minor:
            return frozenset()
        return frozenset(visits | minor)


def _reduced(lines: tuple[LineEstimate, ...], paired: frozenset[int]) -> tuple[LineEstimate, ...]:
    highest = max(sorted(paired), key=lambda index: lines[index].amount or Decimal("0"))
    return tuple(
        LineEstimate(line.code, _cents(line.amount * SAME_DAY_REDUCTION))
        if index in paired and index != highest and line.amount is not None
        else line
        for index, line in enumerate(lines)
    )


def _cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def rate_setting_for(place_code: str) -> RateSetting | None:
    if place_code in FACILITY_PLACES:
        return "facility"
    if place_code in NON_FACILITY_PLACES:
        return "non_facility"
    return None


def fee_schedule_for(service_date: date) -> FeeSchedule | None:
    year = str(service_date.year)
    return _schedule(year).on(service_date) if year in CALENDAR_YEARS else None


def closest_fee_schedule(service_date: date | None) -> FeeSchedule:
    if service_date is None:
        return _schedule(UNDATED_YEAR)
    return _schedule(min(max(str(service_date.year), CALENDAR_YEARS[0]), CALENDAR_YEARS[-1]))


@cache
def conversion_factor_changes() -> tuple[date, ...]:
    manifests = (read_manifest(DATA_DIR / f"pfs_rvu_{year}.meta.json") for year in CALENDAR_YEARS)
    return tuple(date.fromisoformat(found) for manifest in manifests if (found := manifest.get("conversionFactorFrom")))


@cache
def _schedule(year: str) -> FeeSchedule:
    return load_fee_schedule(year)


def load_fee_schedule(year: str, *, data_dir: Path = DATA_DIR) -> FeeSchedule:
    manifest = read_manifest(data_dir / f"pfs_rvu_{year}.meta.json")
    message = f"pfs_rvu_{year} does not match its manifest checksum"
    raw = verified_bytes(data_dir / manifest["artefact"], manifest["artefactSha256"], FeeDataCorrupt, message)
    rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8")), delimiter="\t")
    values = {row["code"]: _relative_values(row) for row in rows}
    payable = sum(1 for item in values.values() if item.is_payable())
    expected = (manifest["totalCodes"], manifest["payableCodes"])
    if (len(values), payable) != expected:
        raise FeeDataCorrupt(
            f"pfs_rvu_{year} has {len(values)} codes ({payable} payable), manifest says {expected[0]} ({expected[1]})"
        )
    return FeeSchedule(
        manifest["release"],
        Decimal(manifest["conversionFactor"]),
        MappingProxyType(values),
        calendar_year=int(manifest["calendarYear"]),
        earlier=_earlier_factor(year, manifest),
    )


def _earlier_factor(year: str, manifest: Mapping[str, Any]) -> EarlierFactor | None:
    described = manifest.get("earlierConversionFactor")
    starts = manifest.get("conversionFactorFrom")
    if described is None and starts is None:
        return None
    if described is None or starts is None:
        raise FeeDataCorrupt(f"pfs_rvu_{year} names conversionFactorFrom and earlierConversionFactor only together")
    through = date.fromisoformat(described["servesThrough"])
    if through + timedelta(days=1) != date.fromisoformat(starts):
        raise FeeDataCorrupt(f"pfs_rvu_{year} earlier conversion factor ends {through}, not the day before {starts}")
    return EarlierFactor(described["release"], Decimal(described["conversionFactor"]), through)


def _relative_values(row: Mapping[str, str]) -> RelativeValues:
    return RelativeValues(
        row["code"],
        row["status"],
        Decimal(row["work_rvu"]),
        Decimal(row["pe_rvu_nonfacility"]),
        Decimal(row["pe_rvu_facility"]),
        Decimal(row["mp_rvu"]),
        row["global_days"],
    )


def pays_more(first: str, second: str, *, service_date: date | None, place_code: str | None = None) -> bool:
    schedule = fee_schedule_for(service_date) if service_date else _schedule(UNDATED_YEAR)
    if schedule is None:
        return False
    setting = rate_setting_for(place_code) if place_code else None
    higher = schedule.unit_amount(first, setting or "non_facility")
    lower = schedule.unit_amount(second, setting or "non_facility")
    return higher is not None and lower is not None and higher > lower
