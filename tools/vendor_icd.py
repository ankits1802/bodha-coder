from __future__ import annotations

import argparse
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

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "app" / "codes" / "data"
USER_AGENT = "Mozilla/5.0 (compatible; data-fetch)"
DOWNLOAD_SECONDS = 300
HEADER = ("code", "undotted", "billable", "short_desc", "long_desc", "parent_code", "depth")
ORDER_FILE = re.compile(r"(^|/)icd10cm[-_]order[-_]\d{4}\.txt$")
ORDER_NUMBER = re.compile(r"^\d{5}$")
CODE = re.compile(r"^[A-Z](?:[0-9][0-9A-Z]|[A-Z][0-9])[0-9A-Z]{0,4}$")
BILLABLE = ("0", "1")
CATEGORY_LENGTH = 3
FISCAL_YEAR_START_MONTH = 10
UPDATE_SEPARATOR = "-"
TRANSFORM = (
    "every row of the order file: the code with its dot after the third character, the undotted code, the billable "
    "flag, the short and long descriptions, the nearest listed ancestor code and the number of listed ancestors"
)


class SourceProblem(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, sources: Path | None) -> bytes:
    local = sources / url.rsplit("/", 1)[1].replace("%20", " ") if sources else None
    if local is not None and local.is_file():
        return local.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_SECONDS) as reply:
        return reply.read()


def order_member(archive: zipfile.ZipFile) -> str:
    members = [name for name in archive.namelist() if ORDER_FILE.search(name)]
    if len(members) != 1:
        raise SourceProblem(f"the zip holds {members}, expected one ICD-10-CM order file")
    return members[0]


def order_rows(text: str) -> list[tuple[str, str, str, str]]:
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        number, code, billable = line[0:5], line[6:13].strip(), line[14:15]
        if not ORDER_NUMBER.match(number) or not CODE.match(code) or billable not in BILLABLE:
            raise SourceProblem(f"an order file row cannot be read: {line[:40]!r}")
        rows.append((code, billable, line[16:76].strip(), line[77:].strip()))
    if len({row[0] for row in rows}) != len(rows):
        raise SourceProblem("the order file lists a code twice")
    return rows


def dotted(code: str) -> str:
    return f"{code[:CATEGORY_LENGTH]}.{code[CATEGORY_LENGTH:]}" if len(code) > CATEGORY_LENGTH else code


def parent_of(code: str, known: set[str]) -> str | None:
    return next((code[:size] for size in range(len(code) - 1, CATEGORY_LENGTH - 1, -1) if code[:size] in known), None)


def depth_of(code: str, known: set[str]) -> int:
    depth, parent = 0, parent_of(code, known)
    while parent is not None:
        depth, parent = depth + 1, parent_of(parent, known)
    return depth


def artefact_body(rows: list[tuple[str, str, str, str]]) -> str:
    known = {row[0] for row in rows}
    lines = ["\t".join(HEADER)]
    for code, billable, short, long in rows:
        parent = dotted(found) if (found := parent_of(code, known)) else ""
        lines.append("\t".join((dotted(code), code, billable, short, long, parent, str(depth_of(code, known)))))
    return "\n".join(lines) + "\n"


def served(release: str, through: str | None) -> tuple[str, str]:
    year, _, month = release.partition(UPDATE_SEPARATOR)
    first = date(int(year), int(month), 1) if month else date(int(year) - 1, FISCAL_YEAR_START_MONTH, 1)
    last = date(int(year), FISCAL_YEAR_START_MONTH, 1) - timedelta(days=1)
    if through is not None and not first <= date.fromisoformat(through) <= last:
        raise SourceProblem(f"release {release} cannot serve through {through}")
    return first.isoformat(), through or last.isoformat()


def build(args: argparse.Namespace) -> dict[str, object]:
    raw = download(args.url, args.sources)
    archive = zipfile.ZipFile(io.BytesIO(raw))
    member = order_member(archive)
    source = archive.read(member)
    rows = order_rows(source.decode("ascii"))
    body = artefact_body(rows).encode("utf-8")
    artefact = gzip.compress(body, compresslevel=9, mtime=0)
    name = f"icd10cm_{args.release}.tsv.gz"
    serves_from, serves_through = served(args.release, args.serves_through)
    manifest = {
        "release": args.release,
        "sourcePage": args.page,
        "sourceUrl": args.url,
        "retrievedOn": args.retrieved_on,
        "sourceZipBytes": len(raw),
        "sourceZipSha256": sha256(raw),
        "orderFile": member,
        "orderFileSha256": sha256(source),
        "servesFrom": serves_from,
        "servesThrough": serves_through,
        "transform": TRANSFORM,
        "totalCodes": len(rows),
        "billableCodes": sum(1 for row in rows if row[1] == "1"),
        "artefact": name,
        "artefactSha256": sha256(artefact),
        "contentSha256": sha256(body),
    }
    (args.out / name).write_bytes(artefact)
    path = args.out / f"icd10cm_{args.release}.meta.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--page", required=True)
    parser.add_argument("--serves-through")
    parser.add_argument("--retrieved-on", default=date.today().isoformat())
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    manifest = build(parse_args(argv))
    sys.stdout.write(f"{manifest['release']}: {manifest['totalCodes']} codes, {manifest['billableCodes']} billable\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
