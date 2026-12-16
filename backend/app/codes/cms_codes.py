from __future__ import annotations

import gzip
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from types import MappingProxyType

from app.codes.artefacts import read_manifest, verified_bytes
from app.codes.fees import UNDATED_YEAR, closest_fee_schedule

__all__ = [
    "CmsCodesCorrupt",
    "CodeDates",
    "CodeStanding",
    "cms_code_dates",
    "code_standing",
    "is_priced",
    "load_cms_code_dates",
]

DATA_DIR = Path(__file__).resolve().parent / "data"
MANIFEST = "cms_codes.meta.json"
SCHEMA_VERSION = 1
HEADER = "code\tadded\tterminated"
COLUMNS = 3
CODE_LENGTH = 5


class CmsCodesCorrupt(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CodeDates:
    added: date | None
    terminated: date | None


@dataclass(frozen=True, slots=True)
class CodeStanding:
    confirmed: bool
    starts: date | None = None
    ended: date | None = None


CONFIRMED = CodeStanding(confirmed=True)
UNLISTED = CodeStanding(confirmed=False)


def code_standing(code: str, service_date: date | None) -> CodeStanding:
    clean = code.strip().upper()
    first, last = (service_date, service_date) if service_date else _undated_span()
    dates = cms_code_dates().get(clean)
    if dates is None:
        return CONFIRMED if closest_fee_schedule(service_date).relative_values(clean) is not None else UNLISTED
    if dates.added is not None and dates.added > last:
        return CodeStanding(confirmed=False, starts=dates.added)
    if dates.terminated is not None and dates.terminated < first:
        return CodeStanding(confirmed=False, ended=dates.terminated)
    return CONFIRMED


def is_priced(code: str, service_date: date | None) -> bool:
    values = closest_fee_schedule(service_date).relative_values(code)
    return values is not None and values.is_payable()


def _undated_span() -> tuple[date, date]:
    year = int(UNDATED_YEAR)
    return date(year, 1, 1), date(year, 12, 31)


@cache
def cms_code_dates() -> Mapping[str, CodeDates]:
    return load_cms_code_dates()


def load_cms_code_dates(*, data_dir: Path = DATA_DIR) -> Mapping[str, CodeDates]:
    manifest = read_manifest(data_dir / MANIFEST)
    if manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise CmsCodesCorrupt(f"{MANIFEST} has schema version {manifest.get('schemaVersion')}, expected 1")
    name = manifest["artefact"]
    message = f"{name} does not match its manifest checksum"
    raw = verified_bytes(data_dir / name, manifest["artefactSha256"], CmsCodesCorrupt, message)
    first, _, rows = gzip.decompress(raw).decode("ascii").partition("\n")
    if first != HEADER:
        raise CmsCodesCorrupt(f"{name} starts with {first!r}, expected {HEADER!r}")
    dates = dict(_row(line) for line in rows.splitlines())
    if len(dates) != manifest["rows"]:
        raise CmsCodesCorrupt(f"{name} has {len(dates)} codes, manifest says {manifest['rows']}")
    return MappingProxyType(dates)


def _row(line: str) -> tuple[str, CodeDates]:
    fields = line.split("\t")
    if len(fields) != COLUMNS or len(fields[0]) != CODE_LENGTH:
        raise CmsCodesCorrupt(f"code row {line!r} cannot be read")
    code, added, terminated = fields
    return code, CodeDates(_day(added), _day(terminated))


def _day(text: str) -> date | None:
    return date.fromisoformat(text) if text else None
