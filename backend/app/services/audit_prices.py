from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cache
from itertools import product
from typing import Any

from sqlalchemy import ARRAY, ColumnElement, Date, Numeric, String, and_, case, cast, func, literal, select
from sqlalchemy.sql.selectable import CTE

from app.codes.em import EM_FAMILIES
from app.codes.fees import (
    CALENDAR_YEARS,
    FACILITY_PLACES,
    NON_FACILITY_PLACES,
    RateSetting,
    conversion_factor_changes,
    fee_schedule_for,
)

__all__ = ["EmPrice", "em_prices", "inline_array", "price_days", "price_match", "price_table", "priced_on"]

SETTINGS: tuple[RateSetting, ...] = ("facility", "non_facility")
EM_CODES = tuple(sorted(level.code for family in EM_FAMILIES for level in family.levels))
PRICE_TABLE = "em_prices"
AMOUNT = Numeric(12, 2)


@dataclass(frozen=True)
class EmPrice:
    code: str
    setting: RateSetting
    day: date
    amount: Decimal


def price_days() -> tuple[date, ...]:
    starts = {date(int(year), 1, 1) for year in CALENDAR_YEARS}
    return tuple(sorted(starts | set(conversion_factor_changes())))


@cache
def em_prices() -> tuple[EmPrice, ...]:
    found: list[EmPrice] = []
    for day, setting, code in product(price_days(), SETTINGS, EM_CODES):
        schedule = fee_schedule_for(day)
        amount = schedule.unit_amount(code, setting) if schedule is not None else None
        if amount is not None:
            found.append(EmPrice(code, setting, day, amount))
    return tuple(found)


def priced_on(service_date: ColumnElement[date]) -> ColumnElement[date]:
    year_start = cast(func.date_trunc("year", service_date), Date)
    periods = [
        (and_(service_date >= day, service_date < date(day.year + 1, 1, 1)), day) for day in conversion_factor_changes()
    ]
    return case(*periods, else_=year_start) if periods else year_start


def price_table() -> CTE:
    rows = em_prices()
    return select(
        func.unnest(inline_array([row.code for row in rows], ARRAY(String))).label("code"),
        func.unnest(inline_array([row.setting for row in rows], ARRAY(String))).label("setting"),
        cast(func.unnest(inline_array([row.day for row in rows], ARRAY(Date))), Date).label("day"),
        func.unnest(inline_array([row.amount for row in rows], ARRAY(AMOUNT))).label("amount"),
    ).cte(PRICE_TABLE)


def inline_array(values: list[Any], kind: ARRAY[Any]) -> ColumnElement[Any]:
    return literal(values, kind, literal_execute=True)


def price_match(
    prices: CTE, code: ColumnElement[str | None], place_code: ColumnElement[str], service_date: ColumnElement[date]
) -> ColumnElement[bool]:
    return and_(
        prices.c.code == code, prices.c.setting == _setting(place_code), prices.c.day == priced_on(service_date)
    )


def _setting(place_code: ColumnElement[str]) -> ColumnElement[str | None]:
    return case(
        (place_code.in_(sorted(FACILITY_PLACES)), literal(SETTINGS[0])),
        (place_code.in_(sorted(NON_FACILITY_PLACES)), literal(SETTINGS[1])),
        else_=None,
    )
