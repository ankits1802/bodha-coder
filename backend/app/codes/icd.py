from __future__ import annotations

import csv
import gzip
import io
import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.codes.artefacts import read_manifest, verified_bytes

DATA_DIR = Path(__file__).resolve().parent / "data"
RELEASES = ("2025", "2026", "2027")
FISCAL_YEAR_START_MONTH = 10
FISCAL_YEAR_END = (9, 30)
_UNDOTTED = re.compile(r"^[A-TV-Z][0-9][0-9A-Z][0-9A-Z]{0,4}$")


class IcdReleaseUnavailable(LookupError):
    pass


class IcdDataCorrupt(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class IcdCode:
    code: str
    billable: bool
    description: str
    parent: str | None


def format_icd(code: str) -> str:
    key = code.strip().upper().replace(".", "")
    return f"{key[:3]}.{key[3:]}" if len(key) > 3 else key


def is_icd_shaped(code: str) -> bool:
    return bool(_UNDOTTED.match(code.strip().upper().replace(".", "")))


def fiscal_year_for(service_date: date) -> str:
    year = service_date.year + 1 if service_date.month >= FISCAL_YEAR_START_MONTH else service_date.year
    return str(year)


def served_from(releases: Collection[str] = RELEASES) -> date:
    return date(int(min(releases)) - 1, FISCAL_YEAR_START_MONTH, 1)


def served_through(releases: Collection[str] = RELEASES) -> date:
    return date(int(max(releases)), *FISCAL_YEAR_END)


def code_set_gap(service_date: date, releases: Collection[str] = RELEASES) -> str | None:
    if fiscal_year_for(service_date) in releases:
        return None
    first, last = served_from(releases), served_through(releases)
    if service_date < first:
        return f"No code set for dates of service before {_written(first)}"
    if service_date > last:
        return f"No code set for dates of service after {_written(last)}"
    return f"No code set for dates of service in fiscal year {fiscal_year_for(service_date)}"


def _written(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


class IcdRelease:
    def __init__(self, release: str, codes: dict[str, IcdCode]) -> None:
        self.release = release
        self._codes = codes
        self._children: dict[str, list[str]] = {}
        for entry in codes.values():
            if entry.parent:
                self._children.setdefault(entry.parent, []).append(entry.code)

    def get(self, code: str) -> IcdCode | None:
        return self._codes.get(format_icd(code))

    def more_specific(self, code: str) -> list[IcdCode]:
        found: list[IcdCode] = []
        pending = list(self._children.get(format_icd(code), []))
        while pending:
            entry = self._codes[pending.pop()]
            if entry.billable:
                found.append(entry)
            pending.extend(self._children.get(entry.code, []))
        return sorted(found, key=lambda item: item.code)

    def is_unspecified(self, code: str) -> bool:
        entry = self.get(code)
        return entry is not None and "unspecified" in entry.description.casefold()


class IcdCatalog:
    def __init__(self, releases: dict[str, IcdRelease]) -> None:
        self._releases = releases

    def covers(self, service_date: date) -> bool:
        return fiscal_year_for(service_date) in self._releases

    def for_service_date(self, service_date: date) -> IcdRelease:
        gap = code_set_gap(service_date, self._releases)
        if gap is not None:
            raise IcdReleaseUnavailable(gap)
        return self._releases[fiscal_year_for(service_date)]

    def describe(self, code: str, service_date: date) -> str | None:
        entry = self.for_service_date(service_date).get(code)
        return entry.description if entry is not None else None


def load_release(release: str, *, data_dir: Path = DATA_DIR) -> IcdRelease:
    manifest = read_manifest(data_dir / f"icd10cm_{release}.meta.json")
    message = f"icd10cm_{release} does not match its manifest checksum"
    raw = verified_bytes(data_dir / manifest["artefact"], manifest["artefactSha256"], IcdDataCorrupt, message)
    rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8")), delimiter="\t")
    codes = {
        row["code"]: IcdCode(row["code"], row["billable"] == "1", row["long_desc"], row["parent_code"] or None)
        for row in rows
    }
    if len(codes) != manifest["totalCodes"]:
        raise IcdDataCorrupt(f"icd10cm_{release} has {len(codes)} codes, manifest says {manifest['totalCodes']}")
    return IcdRelease(release, codes)


def load_catalog(*, data_dir: Path = DATA_DIR) -> IcdCatalog:
    return IcdCatalog({release: load_release(release, data_dir=data_dir) for release in RELEASES})
