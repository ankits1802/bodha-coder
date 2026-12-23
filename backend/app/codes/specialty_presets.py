from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from app.codes.cms_codes import code_standing
from app.codes.project_rules import CUSTOM, checked_params
from app.codes.specialties import SPECIALTIES

__all__ = [
    "CONTRACTOR",
    "NATIONAL",
    "PRESET_VERSION",
    "PresetCode",
    "PresetCorrupt",
    "PresetRule",
    "SpecialtyPreset",
    "load_preset",
    "offered_preset",
    "standing_codes",
]

DATA_DIR = Path(__file__).resolve().parent / "data" / "specialties"
PRESET_VERSION = 1
NATIONAL, CONTRACTOR = "national", "contractor"
RULE_SCOPES = (NATIONAL, CONTRACTOR)
SOURCED, UNVERIFIED = "sourced", "unverified"
RULE_STANDINGS = (SOURCED, UNVERIFIED)


class PresetCorrupt(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PresetCode:
    code: str
    label: str
    group: str


@dataclass(frozen=True, slots=True)
class PresetRule:
    id: str
    question: str
    codes: tuple[str, ...]
    needs: str
    scope: str
    status: str
    source: str
    url: str | None
    read_on: date | None

    @property
    def offered(self) -> bool:
        return self.status == SOURCED and self.scope == NATIONAL


@dataclass(frozen=True, slots=True)
class SpecialtyPreset:
    specialty: str
    codes: tuple[PresetCode, ...]
    rules: tuple[PresetRule, ...]


def offered_preset(key: str, day: date) -> SpecialtyPreset:
    preset = load_preset(key)
    codes = tuple(item for item in preset.codes if _stands(item.code, day))
    rules = tuple(found for rule in preset.rules if rule.offered and (found := _standing(rule, day)) is not None)
    return SpecialtyPreset(preset.specialty, codes, rules)


def _standing(rule: PresetRule, day: date) -> PresetRule | None:
    codes = standing_codes(rule.codes, day)
    return None if rule.codes and not codes else replace(rule, codes=codes)


@cache
def load_preset(key: str) -> SpecialtyPreset:
    if key not in {specialty.key for specialty in SPECIALTIES}:
        raise KeyError(key)
    try:
        return _parsed(key, json.loads((DATA_DIR / f"{key}.json").read_text(encoding="utf-8")))
    except (KeyError, TypeError, ValueError) as error:
        raise PresetCorrupt(f"the preset of {key} cannot be read: {error}") from error


def _parsed(key: str, body: Mapping[str, Any]) -> SpecialtyPreset:
    if body["version"] != PRESET_VERSION or body["specialty"] != key:
        raise ValueError("it has another version or specialty")
    codes = tuple(PresetCode(item["code"], item["label"], item["group"]) for item in body["codes"])
    rules = tuple(_rule(item) for item in body["rules"])
    if len({item.code for item in codes}) != len(codes) or len({rule.id for rule in rules}) != len(rules):
        raise ValueError("a code or rule is listed twice")
    return SpecialtyPreset(key, codes, rules)


def _rule(item: Mapping[str, Any]) -> PresetRule:
    if item["scope"] not in RULE_SCOPES or item["status"] not in RULE_STANDINGS:
        raise ValueError(f"rule {item['id']} has an unknown scope or status")
    asked = checked_params(CUSTOM, {"question": item["question"], "codes": item["codes"]})
    return PresetRule(
        id=item["id"],
        question=asked["question"],
        codes=tuple(asked["codes"]),
        needs=item["needs"],
        scope=item["scope"],
        status=item["status"],
        source=item["source"],
        url=item.get("url") or None,
        read_on=date.fromisoformat(item["read_on"]) if item["read_on"] else None,
    )


def standing_codes(codes: Iterable[str], day: date) -> tuple[str, ...]:
    return tuple(code for code in codes if _stands(code, day))


def _stands(code: str, day: date) -> bool:
    return code_standing(code, day).confirmed
