from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass, field

import httpx
from load_api import Answer, LoadApi
from load_plan import PLACE_CODE, VISIT_TYPE, UploadChunk, details_json, file_name, note_pdf, note_text
from load_timings import UPLOAD_P95_SECONDS, Timing

__all__ = ["MAX_UPLOAD_ERRORS", "Target", "UploadTally", "upload_all", "upload_problem"]

MAX_UPLOAD_ERRORS = 10
PROGRESS_EVERY = 20
UPLOAD_NAME = "POST /api/uploads (25 PDFs a request)"


@dataclass(frozen=True)
class Target:
    project_id: str
    provider_id: str
    provider_name: str
    run: str


@dataclass
class UploadTally:
    expected: int
    requests: int
    timing: Timing = field(default_factory=lambda: Timing(UPLOAD_NAME, UPLOAD_P95_SECONDS))
    accepted: int = 0
    answered: int = 0
    started: float = field(default_factory=time.monotonic)

    @property
    def seconds(self) -> float:
        return time.monotonic() - self.started

    def line(self) -> str:
        rate = self.accepted / self.seconds if self.seconds else 0.0
        p95 = self.timing.p95
        latency = f", p95 {p95:.2f} s" if p95 is not None else ""
        return (
            f"uploaded {self.accepted:,}/{self.expected:,} notes in {self.answered}/{self.requests} requests, "
            f"{rate:.1f} notes/s{latency}, {len(self.timing.errors)} failed"
        )


async def upload_all(api: LoadApi, target: Target, planned: list[UploadChunk], concurrency: int) -> UploadTally:
    tally = UploadTally(sum(len(chunk.visits) for chunk in planned), len(planned))
    pending: asyncio.Queue[UploadChunk] = asyncio.Queue()
    for chunk in planned:
        pending.put_nowait(chunk)
    await asyncio.gather(*(_uploader(api, target, pending, tally) for _ in range(concurrency)))
    _say(tally.line())
    return tally


def upload_problem(answer: Answer, sent: int) -> str | None:
    if not answer.ok:
        return answer.problem("the upload")
    body = answer.body if isinstance(answer.body, dict) else {}
    accepted = len(body.get("accepted") or [])
    if accepted == sent:
        return None
    left = {name: len(body.get(name) or []) for name in ("duplicates", "same_visits", "outside_codes")}
    held = ", ".join(f"{count} {name.replace('_', ' ')}" for name, count in left.items() if count)
    return f"{accepted} of {sent} files accepted ({held or 'no reason given'})"


async def _uploader(api: LoadApi, target: Target, pending: asyncio.Queue[UploadChunk], tally: UploadTally) -> None:
    while not pending.empty() and len(tally.timing.errors) < MAX_UPLOAD_ERRORS:
        chunk = pending.get_nowait()
        await _send(api, target, chunk, tally)
        tally.answered += 1
        if tally.answered % PROGRESS_EVERY == 0:
            _say(tally.line())


async def _send(api: LoadApi, target: Target, chunk: UploadChunk, tally: UploadTally) -> None:
    files = await asyncio.to_thread(_files, chunk, target.provider_name)
    try:
        answer = await api.call("POST", "/api/uploads", data=_form(chunk, target), files=files)
    except httpx.HTTPError as error:
        tally.timing.errors.append(f"request {chunk.number}: {type(error).__name__} {error}")
        return
    tally.timing.seconds.append(answer.seconds)
    problem = upload_problem(answer, len(chunk.visits))
    if problem is None:
        tally.accepted += len(chunk.visits)
    else:
        tally.timing.errors.append(f"request {chunk.number}: {problem}")


def _form(chunk: UploadChunk, target: Target) -> dict[str, str]:
    return {
        "visit_type": VISIT_TYPE,
        "details": details_json(chunk, target.provider_id),
        "provider_id": target.provider_id,
        "service_date": chunk.visits[0].service_date.isoformat(),
        "place_code": PLACE_CODE,
        "upload_run": target.run,
        "project_id": target.project_id,
    }


def _files(chunk: UploadChunk, provider_name: str) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [
        ("files", (file_name(visit), note_pdf(note_text(visit, provider_name)), "application/pdf"))
        for visit in chunk.visits
    ]


def _say(line: str) -> None:
    sys.stdout.write(f"[upload] {line}\n")
    sys.stdout.flush()
