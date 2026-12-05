from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Invalid
from app.models import Practice, Provider
from app.services.audit_log import record_activity

__all__ = [
    "DEFAULT_REPEAT_SETTINGS",
    "MAX_DAYS",
    "MAX_SPECIALTIES",
    "MAX_VISITS",
    "MAX_WINDOWS",
    "MIN_DAYS",
    "MIN_VISITS",
    "SETUP_KEY",
    "SPECIALTY_LENGTH",
    "RepeatSettings",
    "RepeatWindow",
    "checked_settings",
    "days_text",
    "is_skipped",
    "repeat_settings",
    "save_repeat_settings",
    "settings_view",
]

SETUP_KEY = "repeat_visits"
SETTINGS_VERSION = 1
MAX_WINDOWS = 5
MIN_DAYS, MAX_DAYS = 1, 365
MIN_VISITS, MAX_VISITS = 2, 50
MAX_SPECIALTIES = 20
SPECIALTY_LENGTH: int = Provider.__table__.c.specialty.type.length
SAVED = "repeat visits saved"


@dataclass(frozen=True, order=True)
class RepeatWindow:
    days: int
    visits: int


@dataclass(frozen=True)
class RepeatSettings:
    windows: tuple[RepeatWindow, ...]
    skip_specialties: tuple[str, ...]


DEFAULT_REPEAT_SETTINGS = RepeatSettings(
    (RepeatWindow(days=7, visits=3), RepeatWindow(days=30, visits=6), RepeatWindow(days=90, visits=10)), ()
)


def repeat_settings(practice: Practice) -> RepeatSettings:
    stored = practice.setup.get(SETUP_KEY)
    if stored is None:
        return DEFAULT_REPEAT_SETTINGS
    if not isinstance(stored, Mapping) or stored.get("version") != SETTINGS_VERSION:
        raise ValueError(f"practice {practice.id} has repeat visit settings of an unknown version")
    windows = [RepeatWindow(days=int(item["days"]), visits=int(item["visits"])) for item in stored["windows"]]
    return checked_settings(windows, [str(name) for name in stored["skip_specialties"]])


def checked_settings(windows: Sequence[RepeatWindow], skip_specialties: Sequence[str]) -> RepeatSettings:
    if len(windows) > MAX_WINDOWS:
        raise Invalid(f"check at most {MAX_WINDOWS} windows")
    for window in windows:
        _check_window(window)
    if len({window.days for window in windows}) != len(windows):
        raise Invalid("each window needs its own number of days")
    return RepeatSettings(tuple(sorted(windows)), _checked_specialties(skip_specialties))


def is_skipped(settings: RepeatSettings, specialty: str | None) -> bool:
    if specialty is None or not specialty.strip():
        return False
    return specialty.strip().casefold() in {name.casefold() for name in settings.skip_specialties}


def settings_view(settings: RepeatSettings) -> dict[str, Any]:
    return {
        "windows": [{"visits": window.visits, "days": window.days} for window in settings.windows],
        "skip_specialties": list(settings.skip_specialties),
    }


async def save_repeat_settings(
    db: AsyncSession, actor: Actor, *, windows: Sequence[RepeatWindow], skip_specialties: Sequence[str]
) -> dict[str, Any]:
    settings = checked_settings(windows, skip_specialties)
    practice = await db.get_one(Practice, actor.practice_id, with_for_update=True, populate_existing=True)
    practice.setup = {**practice.setup, SETUP_KEY: {"version": SETTINGS_VERSION, **settings_view(settings)}}
    record_activity(db, actor, SAVED, practice_id=practice.id, detail=_detail(settings))
    await db.commit()
    return settings_view(settings)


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


def days_text(days: int) -> str:
    return "1 day" if days == 1 else f"{days} days"


def _detail(settings: RepeatSettings) -> str:
    windows = ", ".join(f"{window.visits} in {days_text(window.days)}" for window in settings.windows) or "none"
    skipped = ", ".join(settings.skip_specialties) or "none"
    return f"windows: {windows}; specialties not checked: {skipped}"
