from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path

from split_cases import SplitCase, build_split_set, load_gold_set
from split_scores import report, score

OUT_FILE = Path(__file__).resolve().with_name("out") / "split-set.zip"


def write_split_set(cases: Sequence[SplitCase], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    listed = [
        {
            "id": case.id,
            "shape": case.shape,
            "notes": case.notes,
            "patients": case.patients,
            "left_out": case.left_out,
        }
        for case in cases
    ]
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("cases.json", json.dumps(listed))
        for case in cases:
            archive.writestr(f"{case.id}.pdf", case.pdf)


def report_answers(path: Path, answers: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        cases = {case["id"]: case for case in json.loads(archive.read("cases.json"))}
    found = json.loads(answers.read_text(encoding="utf-8"))
    read = [row for row in found if "error" not in row]
    return f"files not read: {len(found) - len(read)}\n{report([score(cases[row['id']], row) for row in read])}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build files that hold several notes, or score how they were read.")
    parser.add_argument("--file", type=Path, default=OUT_FILE)
    parser.add_argument("--rounds", type=int, default=1, help="times 90 files")
    parser.add_argument("--answers", type=Path, help="what read_in_task.py answered; scores it")
    args = parser.parse_args()
    if args.answers:
        sys.stdout.write(f"{report_answers(args.file, args.answers)}\n")
        return 0
    cases = build_split_set(load_gold_set(), rounds=args.rounds)
    write_split_set(cases, args.file)
    pages = sum(len(pages) for case in cases for pages in case.notes)
    sys.stdout.write(f"wrote {len(cases)} files of {pages} note pages to {args.file}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
