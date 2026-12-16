from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://github.com/microlinkhq/free-email-domains"
SOURCE_FILE = "domains.json"
LICENSE = "MIT, copyright 2017 Microlink (microlink.io); the full text ships beside the list"
LICENSE_OPENING = "The MIT License (MIT)"
TRANSFORM = "entries checked against the domain pattern, de-duplicated, sorted and written one per line"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("domains", type=Path)
    parser.add_argument("license", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--retrieved-on", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "backend"))
    email_domains = importlib.import_module("app.services.email_domains")
    raw = args.domains.read_bytes()
    artefact = ("\n".join(checked_domains(raw, email_domains.DOMAIN_PATTERN)) + "\n").encode("utf-8")
    license_text = args.license.read_text(encoding="utf-8").replace("\r\n", "\n")
    if not license_text.startswith(LICENSE_OPENING):
        raise ValueError(f"the licence does not start with {LICENSE_OPENING!r}")
    manifest_path = email_domains.DOMAIN_LIST
    manifest = {
        "dataset": "free-email-domains, free and disposable email services",
        "source": SOURCE,
        "sourceCommit": args.commit,
        "sourceFile": SOURCE_FILE,
        "sourceFileBytes": len(raw),
        "sourceFileSha256": hashlib.sha256(raw).hexdigest(),
        "retrievedOn": args.retrieved_on,
        "license": LICENSE,
        "licenseFile": email_domains.DOMAIN_LIST_LICENSE,
        "transform": TRANSFORM,
        "artefact": email_domains.DOMAIN_LIST_ARTEFACT,
        "artefactSha256": hashlib.sha256(artefact).hexdigest(),
        "domains": artefact.count(b"\n"),
    }
    folder = manifest_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / manifest["artefact"]).write_bytes(artefact)
    (folder / manifest["licenseFile"]).write_text(license_text, encoding="utf-8", newline="\n")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


def checked_domains(raw: bytes, pattern: re.Pattern[str]) -> list[str]:
    entries = json.loads(raw)
    if not isinstance(entries, list):
        raise ValueError("the list is not a JSON array")
    refused = [entry for entry in entries if not isinstance(entry, str) or not pattern.fullmatch(entry)]
    if refused:
        raise ValueError(f"{len(refused)} entries are not lower-case domains, first {refused[:5]!r}")
    return sorted(set(entries))


if __name__ == "__main__":
    raise SystemExit(main())
