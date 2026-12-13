from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "app" / "codes" / "data"
PAGES = "https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/"
USER_AGENT = "Mozilla/5.0 (compatible; data-fetch)"
DOWNLOAD_SECONDS = 300
HEADER = ("code", "status", "work_rvu", "pe_rvu_nonfacility", "pe_rvu_facility", "mp_rvu", "global_days")
PAYABLE_STATUSES = ("A", "R", "T")
SOURCE_FILE = re.compile(r"^PPRRVU(\d{2}|\d{4})_[A-Za-z]{3}(_nonQPP)?\.csv$")
RELEASED = re.compile(r"RELEASED (\d{2})/(\d{2})/(\d{4})")
CODE = re.compile(r"^[0-9A-Z]{5}$")
RVU = re.compile(r"^\d+\.\d{2}$")
GLOBAL_DAYS = re.compile(r"^(000|010|090|MMM|XXX|YYY|ZZZ)$")
FACTOR = re.compile(r"^\d+\.\d{4}$")
CONVERSION_FACTOR = "CONV FACTOR"
END_OF_FILE = "\x1a"
NON_QPP_SCOPE = "clinicians who are not Qualifying APM Participants (the nonQPP conversion factor)"
ONE_FACTOR_SCOPE = "every clinician (one conversion factor for the year)"
CHANGED_FACTOR_SCOPE = (
    "every clinician: conversionFactor from conversionFactorFrom, the earlierConversionFactor before that day"
)
EARLIER_OPTIONS = ("factor_from", "earlier_release", "earlier_title", "earlier_url")
TRANSFORM = (
    "HCPCS rows of the PPRRVU file with a blank modifier, {values}: status, work RVU, non-facility and "
    "facility practice expense RVUs (NA settings carry the other setting's value, as in the source), "
    "malpractice RVU and global days, sorted by code"
)


class SourceProblem(ValueError):
    pass


class ReleaseFile(NamedTuple):
    facts: dict[str, object]
    rows: list[tuple[str, ...]]
    factor: str
    released: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, sources: Path | None) -> bytes:
    local = sources / url.rsplit("/", 1)[1] if sources else None
    if local is not None and local.is_file():
        return local.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_SECONDS) as reply:
        return reply.read()


def source_member(archive: zipfile.ZipFile) -> str:
    members = [name for name in archive.namelist() if SOURCE_FILE.match(name)]
    if len(members) != 1:
        raise SourceProblem(f"the zip holds {members}, expected one non-QPP PPRRVU csv")
    return members[0]


def header_rows(rows: list[list[str]]) -> tuple[int, list[str]]:
    starts = [index for index, row in enumerate(rows) if row and row[0].strip() == "HCPCS"]
    if len(starts) != 1:
        raise SourceProblem("the PPRRVU file has no single HCPCS header row")
    index = starts[0]
    labels = [
        " ".join(row[column].strip() for row in rows[index - 4 : index + 1]) for column in range(len(rows[index]))
    ]
    return index, [" ".join(label.split()) for label in labels]


def column(labels: list[str], name: str) -> int:
    found = [index for index, label in enumerate(labels) if label == name]
    if not found:
        raise SourceProblem(f"the PPRRVU header has no column {name!r}")
    return found[0]


def relative_values(text: str) -> tuple[list[tuple[str, ...]], str, str]:
    rows = list(csv.reader(io.StringIO(text)))
    released = next((found for row in rows[:10] for cell in row if (found := RELEASED.search(cell))), None)
    if released is None:
        raise SourceProblem("the PPRRVU file names no release date")
    start, labels = header_rows(rows)
    at = {
        "code": 0,
        "modifier": 1,
        "status": column(labels, "STATUS CODE"),
        "work": column(labels, "WORK RVU"),
        "pe_non": column(labels, "NON-FAC PE RVU"),
        "pe_fac": column(labels, "FACILITY PE RVU"),
        "mp": column(labels, "MP RVU"),
        "global": column(labels, "GLOB DAYS"),
        "factor": column(labels, CONVERSION_FACTOR),
    }
    kept, factors = [], set()
    for row in rows[start + 1 :]:
        if not row or not row[0].strip() or row[at["modifier"]].strip() or is_end_of_file(row):
            continue
        kept.append(row_values(row, at))
        factors.add(row[at["factor"]].strip())
    if len(factors) != 1 or not FACTOR.match(next(iter(factors))):
        raise SourceProblem(f"the PPRRVU file carries conversion factors {sorted(factors)}, expected one")
    day = date(int(released[3]), int(released[1]), int(released[2]))
    return sorted(kept), next(iter(factors)), day.isoformat()


def is_end_of_file(row: list[str]) -> bool:
    return row[0] == END_OF_FILE and not any(cell.strip() for cell in row[1:])


def row_values(row: list[str], at: dict[str, int]) -> tuple[str, ...]:
    values = tuple(row[at[name]].strip() for name in ("code", "status", "work", "pe_non", "pe_fac", "mp", "global"))
    readable = CODE.match(values[0]) and all(RVU.match(value) for value in values[2:6]) and GLOBAL_DAYS.match(values[6])
    if not readable:
        raise SourceProblem(f"a PPRRVU row cannot be read: {row[:16]}")
    return values


def is_payable(row: tuple[str, ...]) -> bool:
    return row[1] in PAYABLE_STATUSES and any(float(value) > 0 for value in row[2:6])


def payable(rows: list[tuple[str, ...]]) -> int:
    return sum(1 for row in rows if is_payable(row))


def read_release(url: str, sources: Path | None) -> ReleaseFile:
    raw = download(url, sources)
    archive = zipfile.ZipFile(io.BytesIO(raw))
    member = source_member(archive)
    text = archive.read(member).decode("latin-1")
    rows, factor, released = relative_values(text)
    facts: dict[str, object] = {
        "sourceZipBytes": len(raw),
        "sourceZipSha256": sha256(raw),
        "sourceFile": member,
        "sourceFileSha256": sha256(text.encode("latin-1")),
    }
    return ReleaseFile(facts, rows, factor, released)


def factor_facts(factor: str, args: argparse.Namespace) -> dict[str, str]:
    if args.qualifying_factor is not None:
        return {
            "conversionFactor": factor,
            "conversionFactorScope": NON_QPP_SCOPE,
            "qualifyingApmConversionFactor": args.qualifying_factor,
        }
    if args.factor_from is not None:
        return {
            "conversionFactor": factor,
            "conversionFactorScope": CHANGED_FACTOR_SCOPE,
            "conversionFactorFrom": args.factor_from,
        }
    return {"conversionFactor": factor, "conversionFactorScope": ONE_FACTOR_SCOPE}


def earlier_facts(args: argparse.Namespace, later: list[tuple[str, ...]]) -> dict[str, object]:
    if args.earlier_url is None:
        return {}
    earlier = read_release(args.earlier_url, args.sources)
    by_code = {row[0]: row for row in later}
    differing = [row[0] for row in earlier.rows if is_payable(row) and by_code.get(row[0]) != row]
    if differing:
        raise SourceProblem(f"{args.earlier_release} prices {len(differing)} codes otherwise: {differing[:5]}")
    priced = {row[0] for row in earlier.rows if is_payable(row)}
    starts = date.fromisoformat(args.factor_from)
    described = {
        "release": args.earlier_release,
        "title": args.earlier_title,
        "releasedOn": earlier.released,
        "sourcePage": PAGES + args.earlier_release.lower(),
        "sourceUrl": args.earlier_url,
        **earlier.facts,
        "conversionFactor": earlier.factor,
        "servesFrom": date(starts.year, 1, 1).isoformat(),
        "servesThrough": (starts - timedelta(days=1)).isoformat(),
        "payableCodesPricedAlike": len(priced),
        "payableOnlyInLaterRelease": sum(1 for row in later if is_payable(row) and row[0] not in priced),
    }
    return {"earlierConversionFactor": described}


def build(args: argparse.Namespace) -> dict[str, object]:
    source = read_release(args.url, args.sources)
    body = "\t".join(HEADER) + "\n" + "".join("\t".join(row) + "\n" for row in source.rows)
    artefact = gzip.compress(body.encode("ascii"), compresslevel=9, mtime=0)
    name = f"pfs_rvu_{args.year}.tsv.gz"
    manifest = {
        "release": args.release,
        "calendarYear": args.year,
        "title": args.title,
        "releasedOn": source.released,
        "sourcePage": args.page or PAGES + args.release.lower(),
        "sourceUrl": args.url,
        "retrievedOn": args.retrieved_on,
        **source.facts,
        **factor_facts(source.factor, args),
        **earlier_facts(args, source.rows),
        "payableStatuses": list(PAYABLE_STATUSES),
        "transform": TRANSFORM.format(values="nonQPP values" if args.qualifying_factor else "values"),
        "artefact": name,
        "artefactSha256": sha256(artefact),
        "contentSha256": sha256(body.encode("ascii")),
        "totalCodes": len(source.rows),
        "payableCodes": payable(source.rows),
    }
    (args.out / name).write_bytes(artefact)
    path = args.out / f"pfs_rvu_{args.year}.meta.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--qualifying-factor")
    parser.add_argument("--factor-from")
    parser.add_argument("--earlier-release")
    parser.add_argument("--earlier-title")
    parser.add_argument("--earlier-url")
    parser.add_argument("--page")
    parser.add_argument("--retrieved-on", default=date.today().isoformat())
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    args = parser.parse_args(argv)
    given = [getattr(args, name) is not None for name in EARLIER_OPTIONS]
    if any(given) and not all(given):
        parser.error("--factor-from, --earlier-release, --earlier-title and --earlier-url go together")
    return args


def main(argv: list[str]) -> int:
    manifest = build(parse_args(argv))
    sys.stdout.write(
        f"{manifest['release']}: {manifest['totalCodes']} codes, {manifest['payableCodes']} payable, "
        f"conversion factor {manifest['conversionFactor']}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
