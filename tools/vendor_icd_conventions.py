from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "app" / "codes" / "data"
SCHEMA_VERSION = 1
USER_AGENT = "Mozilla/5.0 (compatible; data-fetch)"
DOWNLOAD_SECONDS = 300
TABULAR = re.compile(r"(^|/)icd10cm[-_]tabular[-_]+\d{4}\.xml$")
HEADER = ("kind", "owner_start", "owner_end", "start", "end")
MANIFESTATION = "manifestation"
EXCLUDES1 = "excludes1"
ELSEWHERE = re.compile(r"\bin\b.*\bclassified elsewhere\b", re.IGNORECASE)
PAREN = re.compile(r"\(([^()]*)\)")
CODE = r"[A-Z](?:[0-9][0-9A-Z]|[A-Z][0-9])(?:\.[0-9A-Z]{0,4})?"
ITEM = re.compile(rf"^(?P<start>{CODE})-?(?:\s*-\s*(?P<end>{CODE})-?)?$")
CHAPTER_RANGE = re.compile(rf"\((?P<start>{CODE})-(?P<end>{CODE})\)\s*$")


class SourceProblem(ValueError):
    pass


@dataclass(frozen=True)
class Owner:
    start: str
    end: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def undotted(code: str) -> str:
    return code.strip().upper().replace(".", "")


def download(url: str, sources: Path | None) -> bytes:
    local = sources / url.rsplit("/", 1)[1].replace("%20", " ") if sources else None
    if local is not None and local.is_file():
        return local.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_SECONDS) as reply:
        return reply.read()


def tabular(raw: bytes) -> tuple[str, bytes]:
    archive = zipfile.ZipFile(io.BytesIO(raw))
    names = [name for name in archive.namelist() if TABULAR.search(name)]
    if len(names) != 1:
        raise SourceProblem(f"the zip holds {names}, expected one tabular XML")
    return names[0], archive.read(names[0])


def note_ranges(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for group in PAREN.findall(text):
        items = [item.strip() for item in group.split(",")]
        parsed = [ITEM.match(item) for item in items]
        if not items or not all(parsed):
            continue
        found += [(undotted(match["start"]), undotted(match["end"] or match["start"])) for match in parsed if match]
    return found


def excludes1_rows(element: ElementTree.Element, owner: Owner) -> Iterator[tuple[str, ...]]:
    for container in element.findall(EXCLUDES1):
        for note in container.findall("note"):
            for start, end in note_ranges(note.text or ""):
                yield (EXCLUDES1, owner.start, owner.end, start, end)


def diag_rows(diag: ElementTree.Element, manifestation: bool) -> Iterator[tuple[str, ...]]:
    code = undotted(diag.findtext("name") or "")
    within = manifestation or bool(ELSEWHERE.search(diag.findtext("desc") or ""))
    if within:
        yield (MANIFESTATION, code, code, "", "")
    yield from excludes1_rows(diag, Owner(code, code))
    for child in diag.findall("diag"):
        yield from diag_rows(child, within)


def chapter_owner(chapter: ElementTree.Element) -> Owner:
    found = CHAPTER_RANGE.search(chapter.findtext("desc") or "")
    if found is None:
        raise SourceProblem(f"chapter {chapter.findtext('name')} names no code range")
    return Owner(undotted(found["start"]), undotted(found["end"]))


def section_owner(section: ElementTree.Element) -> Owner:
    first, _, last = (section.get("id") or "").partition("-")
    return Owner(undotted(first), undotted(last or first))


def convention_rows(xml: bytes) -> list[tuple[str, ...]]:
    root = ElementTree.fromstring(xml)
    rows: list[tuple[str, ...]] = []
    for chapter in root.iter("chapter"):
        rows += excludes1_rows(chapter, chapter_owner(chapter))
        for section in chapter.findall("section"):
            rows += excludes1_rows(section, section_owner(section))
            for diag in section.findall("diag"):
                rows += diag_rows(diag, False)
    return sorted(set(rows))


def build(args: argparse.Namespace) -> dict[str, object]:
    raw = download(args.url, args.sources)
    member, xml = tabular(raw)
    rows = convention_rows(xml)
    body = "\t".join(HEADER) + "\n" + "".join("\t".join(row) + "\n" for row in rows)
    artefact = gzip.compress(body.encode("ascii"), compresslevel=9, mtime=0)
    name = f"icd10cm_conventions_{args.release}.tsv.gz"
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "release": args.release,
        "sourceUrl": args.url,
        "retrievedOn": args.retrieved_on,
        "sourceZipBytes": len(raw),
        "sourceZipSha256": sha256(raw),
        "sourceFile": member,
        "sourceFileSha256": sha256(xml),
        "guidelines": args.guidelines,
        "transform": (
            "manifestation: every code whose title, or an ancestor code's title, reads 'in ... classified elsewhere' "
            "(guideline I.A.13); excludes1: each Excludes1 note of a chapter, section or code with the codes it names "
            "in parentheses, as undotted code prefixes or prefix ranges, owned by the code (and its children), the "
            "section or the chapter range; a parenthesis with words other than codes ('with fifth character 1') is "
            "left out"
        ),
        "artefact": name,
        "artefactSha256": sha256(artefact),
        "manifestationCodes": sum(1 for row in rows if row[0] == MANIFESTATION),
        "excludes1Rows": sum(1 for row in rows if row[0] == EXCLUDES1),
    }
    (args.out / name).write_bytes(artefact)
    path = args.out / f"icd10cm_conventions_{args.release}.meta.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--guidelines", required=True)
    parser.add_argument("--retrieved-on", default=date.today().isoformat())
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    manifest = build(parse_args(argv))
    sys.stdout.write(
        f"ICD-10-CM {manifest['release']}: {manifest['manifestationCodes']} manifestation codes, "
        f"{manifest['excludes1Rows']} Excludes1 rows\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
