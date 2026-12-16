from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass

from load_api import LoadApi, LoadFailed

__all__ = ["Figures", "ReadTally", "read_figures", "wait_for_reads"]

SECONDS_PER_HOUR = 3600


@dataclass(frozen=True)
class Figures:
    total: int
    read: int
    failed: int
    unread: int

    def done(self, expected: int) -> bool:
        return self.total >= expected and self.unread == 0


@dataclass(frozen=True)
class ReadTally:
    figures: Figures
    seconds: float
    timed_out: bool

    def per_hour(self) -> float:
        return self.figures.read * SECONDS_PER_HOUR / self.seconds if self.seconds else 0.0


async def read_figures(api: LoadApi, project_id: str) -> Figures:
    answer = await api.call("GET", f"/api/audits/{project_id}")
    if not answer.ok or not isinstance(answer.body, dict):
        raise LoadFailed(answer.problem("the project"))
    found = answer.body["figures"]
    return Figures(int(found["total"]), int(found["read"]), int(found["failed"]), int(found["unread"]))


async def wait_for_reads(
    api: LoadApi, project_id: str, expected: int, *, since: float, minutes: float, poll_seconds: float
) -> ReadTally:
    deadline = time.monotonic() + minutes * 60
    while True:
        figures = await read_figures(api, project_id)
        seconds = time.monotonic() - since
        _say(progress_line(figures, expected, seconds))
        if figures.done(expected):
            return ReadTally(figures, seconds, timed_out=False)
        if time.monotonic() >= deadline:
            return ReadTally(figures, seconds, timed_out=True)
        await asyncio.sleep(poll_seconds)


def progress_line(figures: Figures, expected: int, seconds: float) -> str:
    rate = figures.read / seconds * 60 if seconds else 0.0
    left = max(expected - figures.read - figures.failed, 0)
    eta = f"{left / rate:.0f} min" if rate else "unknown"
    return (
        f"read {figures.read:,}/{expected:,}, failed {figures.failed:,}, waiting {figures.unread:,}, "
        f"{rate:.0f} reads/min since the first upload, about {eta} left"
    )


def _say(line: str) -> None:
    sys.stdout.write(f"[read] {line}\n")
    sys.stdout.flush()
