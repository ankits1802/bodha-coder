from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any

from load_api import Answer, LoadApi
from load_timings import DETAIL_P95_SECONDS, LIST_P95_SECONDS, PROJECT_P95_SECONDS, Timing

__all__ = ["Folders", "Probe", "find_folders", "folder_problems", "measure", "probes", "queue_problems"]

PAGE_SIZE = 50
WARM_UP = 1
FOLDER_KINDS = ("month", "week")
NOTE_DETAIL = "GET /api/notes/{id} (note detail)"


@dataclass(frozen=True)
class Probe:
    name: str
    path: str
    params: dict[str, str] = field(default_factory=dict)
    limit: float = LIST_P95_SECONDS


@dataclass(frozen=True)
class Folders:
    month: str | None
    week: str | None
    problems: tuple[str, ...] = ()


def probes(project_id: str, expected: int, folders: Folders) -> list[Probe]:
    scope = {"project_id": project_id}
    audit = f"/api/audits/{project_id}"
    deep = {"offset": str(expected // 2 // PAGE_SIZE * PAGE_SIZE)}
    found = [
        Probe("GET /api/notes (project queue)", "/api/notes", scope),
        Probe("GET /api/notes lane=coder", "/api/notes", {**scope, "lane": "coder"}),
        Probe("GET /api/notes sort=impact", "/api/notes", {**scope, "sort": "impact"}),
        Probe(f"GET /api/notes offset={deep['offset']}", "/api/notes", {**scope, **deep}),
        Probe("GET /api/notes (practice queue)", "/api/notes"),
        Probe("GET /api/notes/batches", "/api/notes/batches", scope),
        Probe("GET /api/batches (recent uploads)", "/api/batches"),
        *_folder_lists("GET /api/notes/folders", "/api/notes/folders", scope),
        Probe("GET /api/audits/{id}", audit, limit=PROJECT_P95_SECONDS),
        Probe("GET /api/audits/{id}/review", f"{audit}/review", limit=PROJECT_P95_SECONDS),
        Probe("GET /api/audits/{id}/notes", f"{audit}/notes"),
        Probe(f"GET /api/audits/{{id}}/notes offset={deep['offset']}", f"{audit}/notes", deep),
        *_folder_lists("GET /api/audits/{id}/notes/folders", f"{audit}/notes/folders", {}),
    ]
    return [*found, *_folder_probes(project_id, folders)]


async def measure(api: LoadApi, chosen: list[Probe], note_ids: list[str], samples: int) -> list[Timing]:
    timings = []
    for probe in chosen:
        calls = [(probe.path, probe.params)] * (samples + WARM_UP)
        timings.append(await _sample(api, Timing(probe.name, probe.limit), calls))
    paths = [(f"/api/notes/{note_id}", {}) for note_id in (note_ids * (samples + WARM_UP))[: samples + WARM_UP]]
    timings.append(await _sample(api, Timing(NOTE_DETAIL, DETAIL_P95_SECONDS), paths))
    return timings


async def find_folders(api: LoadApi, project_id: str, expected: int, months: int) -> Folders:
    found: dict[str, str | None] = {}
    problems: list[str] = []
    for by in FOLDER_KINDS:
        answer = await api.call("GET", "/api/notes/folders", params={"project_id": project_id, "by": by})
        if not answer.ok:
            problems.append(answer.problem(f"GET /api/notes/folders by={by}"))
            found[by] = None
            continue
        listed = answer.body.get("folders") or []
        problems += folder_problems(by, listed, expected, months)
        found[by] = listed[0]["id"] if listed else None
    return Folders(found["month"], found["week"], tuple(problems))


def folder_problems(by: str, listed: list[dict[str, Any]], expected: int, months: int) -> list[str]:
    counted = sum(int(folder["total"]) for folder in listed)
    problems = [] if counted == expected else [f"the {by} folders hold {counted:,} notes, not {expected:,}"]
    if by == "month" and len(listed) < months:
        problems.append(f"{len(listed)} month folders, not at least {months}")
    return problems


def queue_problems(answer: Answer, expected: int) -> list[str]:
    if not answer.ok or not isinstance(answer.body, dict):
        return [answer.problem("the project queue")]
    total, failed = int(answer.body.get("all_total", -1)), int(answer.body.get("failed", -1))
    problems = [] if total == expected else [f"the project queue lists {total:,} notes, not {expected:,}"]
    return problems if failed == 0 else [*problems, f"the project queue shows {failed:,} failed reads"]


def _folder_lists(name: str, path: str, scope: dict[str, str]) -> list[Probe]:
    return [Probe(f"{name} by={by}", path, {**scope, "by": by}) for by in FOLDER_KINDS]


def _folder_probes(project_id: str, folders: Folders) -> list[Probe]:
    scope = {"project_id": project_id}
    audit = f"/api/audits/{project_id}/notes"
    found = []
    for kind, folder in (("month", folders.month), ("week", folders.week)):
        if folder:
            found.append(Probe(f"GET /api/notes folder=<{kind}>", "/api/notes", {**scope, "folder": folder}))
            found.append(Probe(f"GET /api/audits/{{id}}/notes folder=<{kind}>", audit, {"folder": folder}))
    return found


async def _sample(api: LoadApi, timing: Timing, calls: list[tuple[str, dict[str, str]]]) -> Timing:
    for index, (path, params) in enumerate(calls):
        answer = await api.call("GET", path, params=params)
        if not answer.ok:
            timing.errors.append(answer.problem(timing.name))
            break
        if index >= WARM_UP:
            timing.seconds.append(answer.seconds)
    _say(timing)
    return timing


def _say(timing: Timing) -> None:
    p95 = "-" if timing.p95 is None else f"{timing.p95 * 1000:.0f} ms"
    sys.stdout.write(f"[measure] {timing.name}: {len(timing.seconds)} samples, p95 {p95}\n")
    sys.stdout.flush()
