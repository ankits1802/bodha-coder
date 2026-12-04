from __future__ import annotations

import csv
import gzip
import io
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import combinations
from pathlib import Path
from types import MappingProxyType

from app.codes.artefacts import read_manifest, verified_bytes
from app.codes.billing_codes import Code
from app.codes.icd import RELEASES
from app.codes.payer_rules import PayerFlag, code_labels

__all__ = [
    "IcdConventionsCorrupt",
    "IcdConventions",
    "conventions_for",
    "first_listed_order",
    "icd_flags",
    "is_manifestation",
    "load_conventions",
]

DATA_DIR = Path(__file__).resolve().parent / "data"
SCHEMA_VERSION = 1
COLUMNS = ("kind", "owner_start", "owner_end", "start", "end")
MANIFESTATION = "manifestation"
EXCLUDES1 = "excludes1"
Span = tuple[str, str]


class IcdConventionsCorrupt(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class IcdConventions:
    release: str
    manifestations: frozenset[str]
    excludes_by_code: Mapping[str, tuple[Span, ...]]
    excludes_by_range: tuple[tuple[Span, Span], ...]

    def is_manifestation(self, code: str) -> bool:
        return _key(code) in self.manifestations

    def excludes1_pairs(self, codes: Iterable[str]) -> list[tuple[str, str]]:
        unique = list(dict.fromkeys(_key(code) for code in codes))
        return [(first, second) for first, second in combinations(unique, 2) if self._excluded(first, second)]

    def _excluded(self, first: str, second: str) -> bool:
        return self._excludes(first, second) or self._excludes(second, first)

    def _excludes(self, owner: str, other: str) -> bool:
        spans = [span for size in range(3, len(owner) + 1) for span in self.excludes_by_code.get(owner[:size], ())]
        spans += [span for owned, span in self.excludes_by_range if _covers(owned, owner)]
        return any(_covers(span, other) for span in spans)


def load_conventions(release: str, *, data_dir: Path = DATA_DIR) -> IcdConventions:
    name = f"icd10cm_conventions_{release}"
    manifest = read_manifest(data_dir / f"{name}.meta.json")
    if manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise IcdConventionsCorrupt(f"{name} manifest is not schema version {SCHEMA_VERSION}")
    message = f"{name} does not match its manifest checksum"
    raw = verified_bytes(data_dir / manifest["artefact"], manifest["artefactSha256"], IcdConventionsCorrupt, message)
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(raw).decode("ascii")), delimiter="\t"))
    if rows and tuple(rows[0]) != COLUMNS:
        raise IcdConventionsCorrupt(f"{name} columns are {tuple(rows[0])}, expected {COLUMNS}")
    conventions = _conventions(release, rows)
    counted = (len(conventions.manifestations), sum(1 for row in rows if row["kind"] == EXCLUDES1))
    if counted != (manifest["manifestationCodes"], manifest["excludes1Rows"]):
        raise IcdConventionsCorrupt(f"{name} has {counted} rows, manifest says otherwise")
    return conventions


@cache
def conventions_for(release: str) -> IcdConventions | None:
    return load_conventions(release) if release in RELEASES else None


def is_manifestation(code: str) -> bool:
    return any(found.is_manifestation(code) for release in RELEASES if (found := conventions_for(release)))


def first_listed_order(diagnoses: Sequence[str]) -> tuple[str, ...]:
    if not diagnoses or not is_manifestation(diagnoses[0]):
        return tuple(diagnoses)
    lead = next((code for code in diagnoses if not is_manifestation(code)), None)
    if lead is None:
        return tuple(diagnoses)
    return (lead, *(code for code in diagnoses if code != lead))


def icd_flags(codes: Sequence[Code], conventions: IcdConventions) -> list[PayerFlag]:
    diagnoses = [code for code in codes if code.type == "ICD-10"]
    flags = []
    if diagnoses and conventions.is_manifestation(diagnoses[0].code):
        flags.append(PayerFlag("manifestation_first", "denial", code_labels(diagnoses[:1])))
    by_key = {_key(code.code): code for code in diagnoses}
    for first, second in conventions.excludes1_pairs(by_key):
        flags.append(PayerFlag("excludes1_pair", "risk", code_labels((by_key[first], by_key[second]))))
    return flags


def _conventions(release: str, rows: list[dict[str, str]]) -> IcdConventions:
    by_code: dict[str, list[Span]] = {}
    by_range: list[tuple[Span, Span]] = []
    for row in rows:
        if row["kind"] != EXCLUDES1:
            continue
        owner, span = (row["owner_start"], row["owner_end"]), (row["start"], row["end"])
        if owner[0] == owner[1]:
            by_code.setdefault(owner[0], []).append(span)
        else:
            by_range.append((owner, span))
    manifestations = frozenset(row["owner_start"] for row in rows if row["kind"] == MANIFESTATION)
    codes = MappingProxyType({owner: tuple(spans) for owner, spans in by_code.items()})
    return IcdConventions(release, manifestations, codes, tuple(by_range))


def _covers(span: Span, code: str) -> bool:
    start, end = span
    return start <= code[: len(start)] and code[: len(end)] <= end


def _key(code: str) -> str:
    return code.strip().upper().replace(".", "")
