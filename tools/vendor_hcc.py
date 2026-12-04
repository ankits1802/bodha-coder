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
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "app" / "codes" / "data"
SCHEMA_VERSION = 2
USER_AGENT = "Mozilla/5.0 (compatible; data-fetch)"
DOWNLOAD_SECONDS = 300
PACKAGE = re.compile(r"^CMS_HCC_v28_\d{4}_[A-Z0-9]+_initial_package_v\d+\.zip$")
INTERNAL = "software/CMS_HCC_v28/data/input/internal/"
FACTORS = "V28_CE_Relative_Factors.csv"
HIERARCHIES = "V28_HCC_Hierarchies.csv"
CATEGORIES = "V28_Diagnosis_Categories.csv"
INTERACTIONS = "V28_Interactions.csv"
MAPPING = re.compile(r"^ICD10_CC_mappings_CMS_HCC_\d{4}_v28_initial\.csv$")
SEGMENTS = {"aged": "COMMUNITY_NA", "disabled": "COMMUNITY_ND", "institutional": "INSTITUTIONAL"}
MAPPING_HEADER = ("icd", "hcc", "mce_age", "age_edit", "sex_edit")
MODEL_HEADER = ("kind", "variable", "label", *SEGMENTS, "drops", "groups", "terms")
COUNT = re.compile(r"^D(\d+)P?$")
HCC = re.compile(r"^HCC\d+$")
BLANK_FACTOR = "0"


class SourceProblem(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, sources: Path | None) -> bytes:
    local = sources / url.rsplit("/", 1)[1] if sources else None
    if local is not None and local.is_file():
        return local.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_SECONDS) as reply:
        return reply.read()


def package(raw: bytes) -> tuple[str, bytes]:
    outer = zipfile.ZipFile(io.BytesIO(raw))
    names = [name for name in outer.namelist() if PACKAGE.match(name)]
    if len(names) != 1:
        raise SourceProblem(f"the zip holds {names}, expected one CMS-HCC V28 package")
    return names[0], outer.read(names[0])


def internal_files(inner: bytes) -> dict[str, bytes]:
    archive = zipfile.ZipFile(io.BytesIO(inner))
    found = {
        name.removeprefix(INTERNAL): archive.read(name) for name in archive.namelist() if name.startswith(INTERNAL)
    }
    mapping = [name for name in found if MAPPING.match(name)]
    wanted = {FACTORS, HIERARCHIES, CATEGORIES, INTERACTIONS}
    if len(mapping) != 1 or not wanted <= set(found):
        raise SourceProblem(f"the package holds {sorted(found)}, expected the V28 tables and one ICD-10 mapping")
    return {name: found[name] for name in sorted(wanted | set(mapping))}


def rows_of(data: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def mapping_rows(data: bytes, payment_hccs: set[str]) -> list[tuple[str, ...]]:
    kept = []
    for row in rows_of(data):
        hcc = f"HCC{int(float(row['CC']))}"
        if hcc not in payment_hccs:
            raise SourceProblem(f"{row['ICD10']} maps to {hcc}, which the hierarchy file does not list")
        sex = row["SEX_EDIT_CONDITION"].strip()
        edits = (
            row["MCE_AGE_CONDITION"].strip(),
            row["AGE_EDIT_CONDITION"].strip(),
            str(int(float(sex))) if sex else "",
        )
        kept.append((row["ICD10"].strip(), hcc, *edits))
    return kept


def model_rows(files: dict[str, bytes]) -> list[tuple[str, ...]]:
    drops = {row["HCC"]: _listed(row, "SecondaryHCC_") for row in rows_of(files[HIERARCHIES])}
    groups = _groups(rows_of(files[CATEGORIES]))
    terms = {row["interaction"]: (row["var_1"].strip(), row["var_2"].strip()) for row in rows_of(files[INTERACTIONS])}
    hccs = {hcc: (" ".join(drops[hcc]), " ".join(groups.get(hcc, ()))) for hcc in drops}
    rows = (_model_row(row, hccs, terms) for row in rows_of(files[FACTORS]))
    return [row for row in rows if row is not None]


def _model_row(
    row: dict[str, str], hccs: dict[str, tuple[str, str]], terms: dict[str, tuple[str, str]]
) -> tuple[str, ...] | None:
    variable = row["Variable"].strip()
    head = (variable, row["Label"].strip(), *(row[column].strip() or BLANK_FACTOR for column in SEGMENTS.values()))
    if HCC.match(variable):
        return ("hcc", *head, *hccs[variable], "")
    if COUNT.match(variable):
        return ("count", *head, "", "", "")
    if variable in terms:
        return ("interaction", *head, "", "", " ".join(terms[variable]))
    return None


def _groups(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    pairs = [(hcc, row["diag_category"]) for row in rows for hcc in _listed(row, "hcc_")]
    groups: dict[str, list[str]] = {}
    for hcc, group in pairs:
        groups.setdefault(hcc, []).append(group)
    return groups


def _listed(row: dict[str, str], prefix: str) -> list[str]:
    return [value.strip() for key, value in row.items() if key.startswith(prefix) and value.strip()]


def tsv_gz(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> bytes:
    text = "\t".join(header) + "\n" + "".join("\t".join(row) + "\n" for row in rows)
    return gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)


def build(args: argparse.Namespace) -> dict[str, object]:
    raw = download(args.url, args.sources)
    name, inner = package(raw)
    files = internal_files(inner)
    model = model_rows(files)
    payment_hccs = {row[1] for row in model if row[0] == "hcc"}
    mapping_name = next(name for name in files if MAPPING.match(name))
    mapping = mapping_rows(files[mapping_name], payment_hccs)
    artefacts = {
        f"hcc_v28_{args.payment_year}_icd.tsv.gz": tsv_gz(MAPPING_HEADER, mapping),
        f"hcc_v28_{args.payment_year}_model.tsv.gz": tsv_gz(MODEL_HEADER, model),
    }
    manifest = manifest_for(args, (raw, name, inner), files, (mapping, model), artefacts)
    for artefact, data in artefacts.items():
        (args.out / artefact).write_bytes(data)
    path = args.out / f"hcc_v28_{args.payment_year}.meta.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def manifest_for(
    args: argparse.Namespace,
    source: tuple[bytes, str, bytes],
    files: dict[str, bytes],
    rows: tuple[list[tuple[str, ...]], list[tuple[str, ...]]],
    artefacts: dict[str, bytes],
) -> dict[str, object]:
    raw, name, inner = source
    mapping, model = rows
    mapping_artefact, model_artefact = artefacts
    return {
        "schemaVersion": SCHEMA_VERSION,
        "model": "CMS-HCC V28",
        "paymentYear": args.payment_year,
        "serviceYear": str(int(args.payment_year) - 1),
        "software": name.removesuffix(".zip"),
        "sourcePage": args.page,
        "sourceUrl": args.url,
        "retrievedOn": args.retrieved_on,
        "sourceZipBytes": len(raw),
        "sourceZipSha256": sha256(raw),
        "packageSha256": sha256(inner),
        "sourceFiles": {file: sha256(data) for file, data in files.items()},
        "icdFiscalYears": args.icd_fiscal_years,
        "segments": SEGMENTS,
        "transform": (
            "ICD-10 rows whose CC is a payment HCC of the hierarchy file, with the MCE age, age and sex edits; HCC, "
            "count and interaction relative factors for the community non-dual aged and disabled segments and the "
            "institutional segment, blank factors written as 0 as the CMS software reads them; hierarchies and "
            "diagnosis categories per HCC; interaction terms from the interactions file"
        ),
        "mappingArtefact": mapping_artefact,
        "mappingSha256": sha256(artefacts[mapping_artefact]),
        "mappingRows": len(mapping),
        "modelArtefact": model_artefact,
        "modelSha256": sha256(artefacts[model_artefact]),
        "categories": sum(1 for row in model if row[0] == "hcc"),
        "countVariables": sum(1 for row in model if row[0] == "count"),
        "interactions": sum(1 for row in model if row[0] == "interaction"),
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--payment-year", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--page", required=True)
    parser.add_argument("--icd-fiscal-years", nargs="+", required=True)
    parser.add_argument("--retrieved-on", default=date.today().isoformat())
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    manifest = build(parse_args(argv))
    sys.stdout.write(
        f"PY {manifest['paymentYear']}: {manifest['mappingRows']} mapping rows, {manifest['categories']} HCCs, "
        f"{manifest['interactions']} interactions\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
