from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.codes.places import INPATIENT_PLACE, NURSING_FACILITY_PLACE, SKILLED_NURSING_PLACE
from app.core.errors import Invalid
from app.models import Practice, Provider

__all__ = [
    "DEFAULT_REPEAT_SETTINGS",
    "MAX_DAYS",
    "MAX_SPECIALTIES",
    "MAX_VISITS",
    "MAX_WINDOWS",
    "MIN_DAYS",
    "MIN_VISITS",
    "ROUNDING_PLACES",
    "ROUNDING_WINDOW_DAYS",
    "SETTINGS_VERSION",
    "SETUP_KEY",
    "SPECIALTY_LENGTH",
    "RepeatSettings",
    "RepeatWindow",
    "checked_settings",
    "days_text",
    "is_skipped",
    "longest_days",
    "repeat_settings",
    "settings_detail",
    "settings_view",
    "stored_settings",
    "windows_for",
]

SETUP_KEY = "repeat_visits"
FIRST_VERSION = 1
SETTINGS_VERSION = 2
MAX_WINDOWS = 5
MIN_DAYS, MAX_DAYS = 1, 365
MIN_VISITS, MAX_VISITS = 2, 50
MAX_SPECIALTIES = 20
SPECIALTY_LENGTH: int = Provider.__table__.c.specialty.type.length
ROUNDING_PLACES = frozenset({INPATIENT_PLACE, SKILLED_NURSING_PLACE, NURSING_FACILITY_PLACE})
ROUNDING_WINDOW_DAYS = 7


@dataclass(frozen=True, order=True)
class RepeatWindow:
    days: int
    visits: int


@dataclass(frozen=True)
class RepeatSettings:
    windows: tuple[RepeatWindow, ...]
    skip_specialties: tuple[str, ...]
    include_facility_rounds: bool


DEFAULT_REPEAT_SETTINGS = RepeatSettings(
    (RepeatWindow(days=7, visits=4), RepeatWindow(days=30, visits=6), RepeatWindow(days=90, visits=10)),
    ("Cardiology",),
    include_facility_rounds=False,
)


def repeat_settings(practice: Practice) -> RepeatSettings:
    stored = practice.setup.get(SETUP_KEY)
    if stored is None:
        return DEFAULT_REPEAT_SETTINGS
    if not isinstance(stored, Mapping) or stored.get("version") not in (FIRST_VERSION, SETTINGS_VERSION):
        raise ValueError(f"practice {practice.id} has repeat visit settings of an unknown version")
    rounds = stored["include_facility_rounds"] if stored["version"] == SETTINGS_VERSION else False
    if not isinstance(rounds, bool):
        raise ValueError(f"practice {practice.id} has repeat visit settings with an unreadable facility rounds value")
    windows = [RepeatWindow(days=int(item["days"]), visits=int(item["visits"])) for item in stored["windows"]]
    names = [str(name) for name in stored["skip_specialties"]]
    return checked_settings(windows, names, include_facility_rounds=rounds)


def checked_settings(
    windows: Sequence[RepeatWindow], skip_specialties: Sequence[str], *, include_facility_rounds: bool
) -> RepeatSettings:
    if len(windows) > MAX_WINDOWS:
        raise Invalid(f"check at most {MAX_WINDOWS} windows")
    for window in windows:
        _check_window(window)
    if len({window.days for window in windows}) != len(windows):
        raise Invalid("each window needs its own number of days")
    specialties = _checked_specialties(skip_specialties)
    return RepeatSettings(tuple(sorted(windows)), specialties, include_facility_rounds=include_facility_rounds)


def is_skipped(settings: RepeatSettings, specialty: str | None) -> bool:
    if specialty is None or not specialty.strip():
        return False
    return specialty.strip().casefold() in {name.casefold() for name in settings.skip_specialties}


def windows_for(settings: RepeatSettings, place_code: str) -> tuple[RepeatWindow, ...]:
    if settings.include_facility_rounds or place_code not in ROUNDING_PLACES:
        return settings.windows
    return tuple(window for window in settings.windows if window.days > ROUNDING_WINDOW_DAYS)


def longest_days(windows: Sequence[RepeatWindow]) -> int:
    if not windows:
        raise ValueError("no repeat visit window to measure")
    return max(window.days for window in windows)


def settings_view(settings: RepeatSettings) -> dict[str, Any]:
    return {
        "windows": [{"visits": window.visits, "days": window.days} for window in settings.windows],
        "skip_specialties": list(settings.skip_specialties),
        "include_facility_rounds": settings.include_facility_rounds,
    }


def stored_settings(settings: RepeatSettings) -> dict[str, Any]:
    return {"version": SETTINGS_VERSION, **settings_view(settings)}


def settings_detail(settings: RepeatSettings) -> str:
    windows = ", ".join(f"{window.visits} in {days_text(window.days)}" for window in settings.windows) or "none"
    skipped = ", ".join(settings.skip_specialties) or "none"
    rounds = "included" if settings.include_facility_rounds else "not included"
    return f"windows: {windows}; specialties not checked: {skipped}; facility rounds: {rounds}"


def days_text(days: int) -> str:
    return "1 day" if days == 1 else f"{days} days"


def _check_window(window: RepeatWindow) -> None:
    if not MIN_DAYS <= window.days <= MAX_DAYS:
        raise Invalid(f"a window is {MIN_DAYS} to {MAX_DAYS} days")
    if not MIN_VISITS <= window.visits <= MAX_VISITS:
        raise Invalid(f"a window counts {MIN_VISITS} to {MAX_VISITS} visits")


def _checked_specialties(names: Sequence[str]) -> tuple[str, ...]:
    if len(names) > MAX_SPECIALTIES:
        raise Invalid(f"skip at most {MAX_SPECIALTIES} specialties")
    cleaned = tuple(name.strip() for name in names)
    if any(not name or len(name) > SPECIALTY_LENGTH for name in cleaned):
        raise Invalid(f"a specialty is 1 to {SPECIALTY_LENGTH} characters")
    if len({name.casefold() for name in cleaned}) != len(cleaned):
        raise Invalid("each specialty is listed once")
    return cleaned
