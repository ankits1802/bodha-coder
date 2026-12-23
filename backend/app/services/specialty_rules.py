from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import PracticeRules
from app.codes.project_rules import CUSTOM
from app.codes.specialties import specialty_named
from app.codes.specialty_presets import offered_preset, standing_codes
from app.core.config import get_settings
from app.models import Practice, Provider, SpecialtyList, utcnow
from app.services.practice_rules import practice_rules

__all__ = [
    "EDITED",
    "PRACTICE_WIDE",
    "PRESET",
    "SpecialtyRules",
    "latest_list",
    "lists_on",
    "review_rules",
    "rules_of_specialty",
    "shipped_rules",
]

EVERY_PRACTICE = "all"
PRESET, EDITED, PRACTICE_WIDE = "preset", "edited", "practice"
CODES = "codes"


@dataclass(frozen=True)
class SpecialtyRules:
    state: str
    codes: tuple[str, ...]
    rules: tuple[dict[str, Any], ...]


def lists_on(practice_id: str) -> bool:
    chosen = {item.strip() for item in get_settings().specialty_presets.split(",")}
    return EVERY_PRACTICE in chosen or practice_id in chosen


def shipped_rules(key: str, day: date) -> SpecialtyRules:
    preset = offered_preset(key, day)
    rules = tuple(
        {
            "id": rule.id,
            "kind": CUSTOM,
            "params": {"question": rule.question, CODES: list(rule.codes)},
            "needs": rule.needs,
            "source": rule.source,
            "url": rule.url,
        }
        for rule in preset.rules
    )
    return SpecialtyRules(PRESET, tuple(item.code for item in preset.codes), rules)


async def latest_list(db: AsyncSession, practice_id: str, key: str, provider_id: str | None) -> SpecialtyList | None:
    scope = SpecialtyList.provider_id.is_(None) if provider_id is None else SpecialtyList.provider_id == provider_id
    return await db.scalar(
        select(SpecialtyList)
        .where(SpecialtyList.practice_id == practice_id, SpecialtyList.specialty == key, scope)
        .order_by(SpecialtyList.revision.desc())
        .limit(1)
    )


async def rules_of_specialty(
    db: AsyncSession, practice_id: str, key: str, provider_id: str | None = None
) -> SpecialtyRules:
    day = utcnow().date()
    own = None if provider_id is None else await latest_list(db, practice_id, key, provider_id)
    if own is not None and not own.restored:
        return _saved(own, EDITED, day)
    shared = await latest_list(db, practice_id, key, None)
    if shared is not None and not shared.restored:
        return _saved(shared, EDITED if provider_id is None else PRACTICE_WIDE, day)
    return shipped_rules(key, day)


def _saved(row: SpecialtyList, state: str, day: date) -> SpecialtyRules:
    rules = tuple(found for rule in row.rules if (found := _standing(rule, day)) is not None)
    return SpecialtyRules(state, standing_codes(row.codes, day), rules)


def _standing(rule: Mapping[str, Any], day: date) -> dict[str, Any] | None:
    named: Collection[str] = rule["params"].get(CODES) or ()
    codes = standing_codes(named, day)
    if named and not codes:
        return None
    return {**rule, "params": {**rule["params"], CODES: list(codes)}} if named else dict(rule)


async def review_rules(db: AsyncSession, practice: Practice, provider_id: str | None) -> PracticeRules | None:
    written = practice_rules(practice)
    codes = await _specialty_codes(db, practice.id, provider_id)
    return replace(written or PracticeRules(), specialty_codes=tuple(codes)) if codes else written


async def _specialty_codes(db: AsyncSession, practice_id: str, provider_id: str | None) -> Sequence[str]:
    if provider_id is None or not lists_on(practice_id):
        return ()
    provider = await db.get(Provider, provider_id)
    specialty = specialty_named(provider.specialty) if provider is not None else None
    if specialty is None:
        return ()
    return (await rules_of_specialty(db, practice_id, specialty.key, provider_id)).codes
