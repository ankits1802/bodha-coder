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
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "app" / "codes" / "data"
SCHEMA_VERSION = 1
ARTEFACT = "cms_codes.tsv.gz"
MANIFEST = "cms_codes.meta.json"
HEADER = ("code", "added", "terminated")
USER_AGENT = "Mozilla/5.0 (compatible; data-fetch)"
DOWNLOAD_SECONDS = 300
CODE = re.compile(r"^[0-9A-Z]{5}$")
DAY = re.compile(r"^\d{8}$")
HCPCS_FILE = re.compile(r"^HCPC\d{4}_[A-Z]{3}_ANWEB\.txt$")
CLFS_FILE = re.compile(r"^PUF_CLFS_CY\d{4}_Q\dV\d+\.csv$")
ASP_FILE = re.compile(r"^section 508 version of .+ Medicare Part B Payment Limit File \d+\.csv$")
PROCEDURE_RECORD = "3"
RECORD_ID = slice(10, 11)
HCPCS_CODE = slice(0, 5)
ADDED = slice(268, 276)
TERMINATED = slice(284, 292)
CLFS_COLUMNS = ("YEAR", "HCPCS")
ASP_COLUMNS = ("HCPCS Code", "HCPCS Code")
TEXT_ENCODING = "latin-1"


class SourceProblem(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    page: str
    raw: bytes
    member: str
    data: bytes


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, sources: list[Path]) -> bytes:
    name = url.rsplit("/", 1)[1]
    local = next((folder / name for folder in sources if (folder / name).is_file()), None)
    if local is not None:
        return local.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_SECONDS) as reply:
        return reply.read()


def source(name: str, given: list[str], pattern: re.Pattern[str], sources: list[Path]) -> Source:
    url, page = given
    raw = download(url, sources)
    archive = zipfile.ZipFile(io.BytesIO(raw))
    members = [member for member in archive.namelist() if pattern.match(member)]
    if len(members) != 1:
        raise SourceProblem(f"the {name} zip holds {archive.namelist()}, expected one file like {pattern.pattern}")
    return Source(name, url, page, raw, members[0], archive.read(members[0]))


def iso_day(text: str) -> str:
    return date(int(text[:4]), int(text[4:6]), int(text[6:])).isoformat()


def hcpcs_dates(data: bytes) -> dict[str, tuple[str, str]]:
    dates: dict[str, tuple[str, str]] = {}
    for line in data.decode(TEXT_ENCODING).splitlines():
        if line[RECORD_ID] != PROCEDURE_RECORD:
            continue
        code, added, ended = line[HCPCS_CODE], line[ADDED], line[TERMINATED].strip()
        readable = CODE.match(code) and DAY.match(added) and (not ended or (DAY.match(ended) and ended >= added))
        if not readable or code in dates:
            raise SourceProblem(f"HCPCS record {line[:11]!r} cannot be read or repeats a code")
        dates[code] = (iso_day(added), iso_day(ended) if ended else "")
    return dates


def listed_codes(data: bytes, columns: tuple[str, str]) -> set[str]:
    first, column = columns
    rows = list(csv.reader(io.StringIO(data.decode(TEXT_ENCODING))))
    start = next((index for index, row in enumerate(rows) if row and row[0].strip() == first), None)
    if start is None or column not in rows[start]:
        raise SourceProblem(f"no header row starts with {first!r} and names {column!r}")
    at = rows[start].index(column)
    codes = {row[at].strip() for row in rows[start + 1 :] if len(row) > at and row[at].strip()}
    odd = sorted(code for code in codes if not CODE.match(code))
    if odd:
        raise SourceProblem(f"{column} holds values that are not codes: {odd[:5]}")
    return codes


def code_rows(dated: dict[str, tuple[str, str]], listed: set[str]) -> list[tuple[str, str, str]]:
    undated = {code: ("", "") for code in listed - set(dated)}
    return sorted((code, *days) for code, days in {**dated, **undated}.items())


def tsv_gz(rows: list[tuple[str, str, str]]) -> bytes:
    text = "\t".join(HEADER) + "\n" + "".join("\t".join(row) + "\n" for row in rows)
    return gzip.compress(text.encode("ascii"), compresslevel=9, mtime=0)


def described(item: Source, codes: int) -> dict[str, object]:
    return {
        "sourcePage": item.page,
        "sourceUrl": item.url,
        "sourceZipBytes": len(item.raw),
        "sourceZipSha256": sha256(item.raw),
        "sourceFile": item.member,
        "sourceFileSha256": sha256(item.data),
        "codes": codes,
    }


def build(args: argparse.Namespace) -> dict[str, object]:
    hcpcs = source("hcpcs", args.hcpcs, HCPCS_FILE, args.sources)
    clfs = source("clfs", args.clfs, CLFS_FILE, args.sources)
    asp = source("asp", args.asp, ASP_FILE, args.sources)
    dated = hcpcs_dates(hcpcs.data)
    lab, drug = listed_codes(clfs.data, CLFS_COLUMNS), listed_codes(asp.data, ASP_COLUMNS)
    rows = code_rows(dated, lab | drug)
    artefact = tsv_gz(rows)
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "retrievedOn": args.retrieved_on,
        "sources": {
            "hcpcs": described(hcpcs, len(dated)),
            "clfs": described(clfs, len(lab)),
            "asp": described(asp, len(drug)),
        },
        "transform": (
            "Every HCPCS Level II procedure code of the alpha-numeric file (record identification code 3) with its "
            "added and termination dates; then each code of the clinical laboratory fee schedule and the Part B "
            "payment limit file that the HCPCS file does not list, with no dates. Code numbers only, no descriptors"
        ),
        "artefact": ARTEFACT,
        "artefactSha256": sha256(artefact),
        "rows": len(rows),
        "datedCodes": len(dated),
        "terminatedCodes": sum(1 for _, ended in dated.values() if ended),
        "undatedCodes": len(rows) - len(dated),
    }
    (args.out / ARTEFACT).write_bytes(artefact)
    (args.out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hcpcs", nargs=2, metavar=("ZIP_URL", "PAGE"), required=True)
    parser.add_argument("--clfs", nargs=2, metavar=("ZIP_URL", "PAGE"), required=True)
    parser.add_argument("--asp", nargs=2, metavar=("ZIP_URL", "PAGE"), required=True)
    parser.add_argument("--retrieved-on", default=date.today().isoformat())
    parser.add_argument("--sources", type=Path, nargs="+", default=[])
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    manifest = build(parse_args(argv))
    sys.stdout.write(
        f"{manifest['rows']} codes: {manifest['datedCodes']} HCPCS Level II with dates "
        f"({manifest['terminatedCodes']} ended), {manifest['undatedCodes']} from the lab and drug files\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
