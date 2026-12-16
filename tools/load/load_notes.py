from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from load_api import Account, LoadApi, LoadFailed
from load_plan import MARKER, chunks, service_days, visit_plan
from load_probes import find_folders, measure, probes, queue_problems
from load_reads import ReadTally, wait_for_reads
from load_timings import Timing, table_lines, timing_view
from load_upload import Target, UploadTally, upload_all

DEFAULT_API = "http://127.0.0.1:8000"
POLL_SECONDS = 30.0
NOTE_PAGES = range(0, 1000, 200)
NOTES_PER_PAGE = 4


@dataclass(frozen=True)
class Choices:
    api: str
    seed: Path
    out: Path
    notes: int
    months: int
    uploaders: int
    read_minutes: float
    samples: int


@dataclass
class Outcome:
    upload: UploadTally | None = None
    reads: ReadTally | None = None
    timings: list[Timing] | None = None
    problems: list[str] | None = None


def arguments() -> Choices:
    parser = argparse.ArgumentParser(description=f"Upload {MARKER} notes into a local stack and time the lists")
    parser.add_argument("--api", default=os.environ.get("LOAD_API_URL", DEFAULT_API))
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path(os.environ.get("LOAD_OUT", "load-timings")))
    parser.add_argument("--notes", type=int, default=int(os.environ.get("LOAD_NOTES", "10000")))
    parser.add_argument("--months", type=int, default=int(os.environ.get("LOAD_MONTHS", "4")))
    parser.add_argument("--uploaders", type=int, default=int(os.environ.get("LOAD_UPLOADERS", "3")))
    parser.add_argument("--read-minutes", type=float, default=float(os.environ.get("LOAD_READ_MINUTES", "120")))
    parser.add_argument("--samples", type=int, default=int(os.environ.get("LOAD_SAMPLES", "20")))
    found = parser.parse_args()
    return Choices(
        found.api, found.seed, found.out, found.notes, found.months, found.uploaders, found.read_minutes, found.samples
    )


async def run(chosen: Choices, outcome: Outcome) -> None:
    seed = json.loads(chosen.seed.read_text(encoding="utf-8").strip().split("\n")[-1])
    account = Account(seed["coder"]["email"], seed["coder"]["password"])
    async with LoadApi.client(chosen.api) as client:
        api = LoadApi(client, seed["host"], account)
        await api.sign_in()
        days = service_days(date.today(), chosen.months)
        target = await _project(api, seed["provider"], days)
        _say(f"project {target.project_id}: {chosen.notes:,} notes over {days[0]} to {days[-1]}")
        started = time.monotonic()
        planned = chunks(visit_plan(chosen.notes, days))
        outcome.upload = await upload_all(api, target, planned, chosen.uploaders)
        outcome.reads = await wait_for_reads(
            api,
            target.project_id,
            outcome.upload.accepted,
            since=started,
            minutes=chosen.read_minutes,
            poll_seconds=POLL_SECONDS,
        )
        outcome.problems = _run_problems(chosen, outcome)
        outcome.timings = await _measured(api, target.project_id, chosen, outcome.problems)


async def _project(api: LoadApi, provider: dict[str, Any], days: list[date]) -> Target:
    body = {
        "name": f"{MARKER} {days[0]:%b %Y} to {days[-1]:%b %Y}",
        "provider_id": provider["id"],
        "starts_on": days[0].isoformat(),
        "ends_on": days[-1].isoformat(),
        "billed_codes": None,
    }
    answer = await api.call("POST", "/api/audits", json=body)
    if not answer.ok:
        raise LoadFailed(answer.problem("creating the project"))
    return Target(answer.body["id"], provider["id"], provider["name"], str(uuid.uuid4()))


async def _measured(api: LoadApi, project_id: str, chosen: Choices, problems: list[str]) -> list[Timing]:
    queue = await api.call("GET", "/api/notes", params={"project_id": project_id})
    problems += queue_problems(queue, chosen.notes)
    folders = await find_folders(api, project_id, chosen.notes, chosen.months)
    problems += folders.problems
    note_ids = await _note_ids(api, project_id)
    return await measure(api, probes(project_id, chosen.notes, folders), note_ids, chosen.samples)


async def _note_ids(api: LoadApi, project_id: str) -> list[str]:
    found: list[str] = []
    for offset in NOTE_PAGES:
        answer = await api.call("GET", "/api/notes", params={"project_id": project_id, "offset": str(offset)})
        rows = answer.body.get("items", []) if answer.ok and isinstance(answer.body, dict) else []
        found += [row["id"] for row in rows[:NOTES_PER_PAGE]]
    return found or ["no-note-listed"]


def _run_problems(chosen: Choices, outcome: Outcome) -> list[str]:
    problems = []
    if outcome.upload.accepted != chosen.notes:
        problems.append(f"{outcome.upload.accepted:,} of {chosen.notes:,} notes uploaded")
    figures = outcome.reads.figures
    if outcome.reads.timed_out:
        problems.append(f"{figures.unread:,} notes unread {chosen.read_minutes:.0f} minutes after the first upload")
    if figures.failed:
        problems.append(f"{figures.failed:,} notes failed to read")
    if figures.read != chosen.notes:
        problems.append(f"{figures.read:,} of {chosen.notes:,} notes read")
    return problems


def report(chosen: Choices, outcome: Outcome) -> list[str]:
    timings = [*([outcome.upload.timing] if outcome.upload else []), *(outcome.timings or [])]
    problems = [*(outcome.problems or []), *(problem for timing in timings for problem in timing.problems())]
    chosen.out.mkdir(parents=True, exist_ok=True)
    summary = _summary(chosen, outcome, timings, problems)
    (chosen.out / "timings.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    lines = [*_headline(chosen, outcome), "", *table_lines(timings)]
    lines += ["", *(f"FAILED: {problem}" for problem in problems)] if problems else ["", "PASSED"]
    (chosen.out / "timings.md").write_text("\n".join(["```", *lines, "```", ""]), encoding="utf-8")
    return lines


def _summary(chosen: Choices, outcome: Outcome, timings: list[Timing], problems: list[str]) -> dict[str, Any]:
    reads = outcome.reads
    return {
        "notes": chosen.notes,
        "months": chosen.months,
        "uploaders": chosen.uploaders,
        "uploaded": outcome.upload.accepted if outcome.upload else 0,
        "upload_seconds": round(outcome.upload.seconds, 1) if outcome.upload else None,
        "read": reads.figures.read if reads else 0,
        "read_seconds": round(reads.seconds, 1) if reads else None,
        "reads_per_hour": round(reads.per_hour()) if reads else None,
        "timings": [timing_view(timing) for timing in timings],
        "problems": problems,
        "passed": not problems,
    }


def _headline(chosen: Choices, outcome: Outcome) -> list[str]:
    lines = [f"{chosen.notes:,} notes over {chosen.months} months, {chosen.uploaders} uploads at a time"]
    if outcome.upload:
        lines.append(f"uploaded {outcome.upload.accepted:,} in {outcome.upload.seconds / 60:.1f} min")
    if outcome.reads:
        reads = outcome.reads
        lines.append(
            f"read {reads.figures.read:,} in {reads.seconds / 60:.1f} min from the first upload "
            f"({reads.per_hour():,.0f} an hour on the demo model)"
        )
    return lines


def main() -> int:
    chosen = arguments()
    outcome = Outcome()
    try:
        asyncio.run(run(chosen, outcome))
    except (LoadFailed, httpx.HTTPError) as error:
        outcome.problems = [*(outcome.problems or []), f"{type(error).__name__}: {error}"]
    lines = report(chosen, outcome)
    sys.stdout.write("\n".join(lines) + "\n")
    passed = not any(line.startswith("FAILED") for line in lines)
    return 0 if passed else 1


def _say(line: str) -> None:
    sys.stdout.write(f"[load] {line}\n")
    sys.stdout.flush()


if __name__ == "__main__":
    raise SystemExit(main())
