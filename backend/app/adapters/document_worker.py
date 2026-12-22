from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Any, BinaryIO

from app.adapters.document_frames import Frame, read_frame, write_frame
from app.adapters.document_tasks import answer_to

try:
    import resource
except ImportError:
    resource = None

__all__ = ["READY", "serve"]

READY = "ready"
KILOBYTE = 1024
MEGABYTE = KILOBYTE * KILOBYTE
NICENESS = 5
KILLED_FIRST = "1000"
PROCESS = Path("/proc/self")
HELD_MEMORY = "VmData:"


def serve(requests: BinaryIO, answers: BinaryIO) -> None:
    held = _held_memory()
    write_frame(answers, {READY: True})
    while _served_one(requests, answers, held):
        pass


def _served_one(requests: BinaryIO, answers: BinaryIO, held: int | None) -> bool:
    frame = read_frame(requests)
    if frame is None:
        return False
    _limit(frame, held)
    found = answer_to(frame)
    write_frame(answers, found.message, found.blobs)
    return True


def _limit(frame: Frame, held: int | None) -> None:
    if resource is None:
        return
    used = resource.getrusage(resource.RUSAGE_SELF)
    seconds = math.ceil(used.ru_utime + used.ru_stime) + frame.message["cpu_seconds"]
    _soft_limit(resource.RLIMIT_CPU, seconds)
    if held is not None:
        _soft_limit(resource.RLIMIT_DATA, held + frame.message["memory_mb"] * MEGABYTE)


def _soft_limit(kind: int, value: int) -> None:
    module: Any = resource
    _, most = module.getrlimit(kind)
    module.setrlimit(kind, (value if most == module.RLIM_INFINITY else min(value, most), most))


def _held_memory() -> int | None:
    status = PROCESS / "status"
    if not status.exists():
        return None
    line = next(line for line in status.read_text().splitlines() if line.startswith(HELD_MEMORY))
    return int(line.split()[1]) * KILOBYTE


def _yield_to_the_app() -> None:
    if resource is None:
        return
    os.nice(NICENESS)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    score = PROCESS / "oom_score_adj"
    if score.exists():
        score.write_text(KILLED_FIRST)


def _own_output() -> BinaryIO:
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    return answers


if __name__ == "__main__":
    _yield_to_the_app()
    serve(sys.stdin.buffer, _own_output())
