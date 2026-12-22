from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.adapters.document_frames import BrokenFrame, Frame, read_frame, write_frame
from app.adapters.document_tasks import FAILED, REFUSALS
from app.adapters.pdf_text import DocumentTooLarge, DocumentTooSlow, DocumentUnreadable
from app.core.config import get_settings
from app.core.deadlines import Deadline
from app.core.errors import Unavailable

__all__ = [
    "CPU_SECONDS",
    "MEMORY_MB",
    "WALL_SECONDS",
    "DocumentPool",
    "DocumentReaderUnavailable",
    "DocumentsBusy",
    "Work",
    "WorkLimits",
    "document_pool",
]

logger = logging.getLogger("bodha.documents")
CPU_SECONDS = 45
WALL_SECONDS = 180
MEMORY_MB = 256
WORKER_MODULE = "app.adapters.document_worker"
PACKAGE_HOME = Path(__file__).resolve().parents[2]
KEPT_VARIABLES = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "PYTHONDONTWRITEBYTECODE")
OUT_OF_CPU = -getattr(signal, "SIGXCPU", 0)
TOO_SLOW = "the file takes too long to read"
TOO_LARGE = "the file needs too much memory to read"
UNREADABLE = "the file could not be read"
NOT_STARTED = "files cannot be read right now; try again"
BUSY = "reading these files took too long; try again with fewer files"


class DocumentReaderUnavailable(Unavailable):
    pass


class DocumentsBusy(Unavailable):
    pass


@dataclass(frozen=True)
class WorkLimits:
    cpu_seconds: int = CPU_SECONDS
    memory_mb: int = MEMORY_MB
    wall_seconds: float = WALL_SECONDS


@dataclass(frozen=True)
class Work:
    task: str
    data: bytes
    options: Mapping[str, Any] = field(default_factory=dict)
    limits: WorkLimits = WorkLimits()

    @property
    def message(self) -> dict[str, Any]:
        limits = {"cpu_seconds": self.limits.cpu_seconds, "memory_mb": self.limits.memory_mb}
        return {"task": self.task, "options": dict(self.options), **limits}


class _Process:
    def __init__(self) -> None:
        self.child = subprocess.Popen(
            [sys.executable, "-m", WORKER_MODULE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=PACKAGE_HOME,
            env={name: os.environ[name] for name in KEPT_VARIABLES if name in os.environ},
        )
        self.ready = False

    def ask(self, work: Work) -> Frame:
        if not self.ready:
            self._next()
            self.ready = True
        write_frame(self.child.stdin, work.message, (work.data,))
        return self._next()

    def _next(self) -> Frame:
        frame = read_frame(self.child.stdout)
        if frame is None:
            raise BrokenFrame("the reading process ended")
        return frame

    @property
    def alive(self) -> bool:
        return self.child.poll() is None

    def end(self) -> int:
        self.child.kill()
        code = self.child.wait()
        for stream in (self.child.stdin, self.child.stdout):
            with contextlib.suppress(OSError):
                stream.close()
        return code


class _Job:
    def __init__(self, work: Work) -> None:
        self.work = work
        self.stopped = False
        self._lock = threading.Lock()
        self._process: _Process | None = None

    def run_on(self, process: _Process) -> Frame:
        timer = threading.Timer(self.work.limits.wall_seconds, self.stop)
        timer.daemon = True
        self._hold(process)
        timer.start()
        try:
            return process.ask(self.work)
        finally:
            timer.cancel()
            self._hold(None)

    def stop(self) -> None:
        with self._lock:
            self.stopped = True
            if self._process is not None:
                self._process.child.kill()

    def _hold(self, process: _Process | None) -> None:
        with self._lock:
            self._process = process
            if process is not None and self.stopped:
                process.child.kill()


class DocumentPool:
    def __init__(self, processes: int) -> None:
        self._threads = ThreadPoolExecutor(processes, "documents")
        self._lock = threading.Lock()
        self._idle: list[_Process] = []

    async def run(self, work: Work, *, until: Deadline | None = None) -> Frame:
        job = _Job(work)
        try:
            async with asyncio.timeout(until.left() if until else None):
                answer = await asyncio.wrap_future(self._threads.submit(self._run, job))
        except TimeoutError as error:
            raise DocumentsBusy(BUSY) from error
        finally:
            job.stop()
        return _checked(answer, work)

    def close(self) -> None:
        self._threads.shutdown(cancel_futures=True)
        while self._idle:
            self._idle.pop().end()

    def _run(self, job: _Job) -> Frame:
        process = self._take()
        try:
            answer = job.run_on(process)
        except (BrokenFrame, OSError) as error:
            raise _ending(process, job) from error
        except BaseException:
            process.end()
            raise
        if job.stopped or answer.message.get("refused") == "too_large":
            process.end()
        else:
            self._give_back(process)
        return answer

    def _take(self) -> _Process:
        with self._lock:
            while self._idle:
                process = self._idle.pop()
                if process.alive:
                    return process
                process.end()
        return _Process()

    def _give_back(self, process: _Process) -> None:
        with self._lock:
            self._idle.append(process)


def _ending(process: _Process, job: _Job) -> Unavailable | DocumentUnreadable:
    code = process.end()
    task = job.work.task
    if not process.ready and not job.stopped:
        logger.error("the document reader did not start for %s (exit %d)", task, code)
        return DocumentReaderUnavailable(NOT_STARTED)
    logger.warning("the document reader was stopped during %s (exit %d)", task, code)
    if job.stopped or (code < 0 and code == OUT_OF_CPU):
        return DocumentTooSlow(TOO_SLOW)
    return DocumentTooLarge(TOO_LARGE)


def _checked(answer: Frame, work: Work) -> Frame:
    kind = answer.message.get("refused")
    if kind is None:
        return answer
    words = answer.message["words"]
    if kind == FAILED:
        logger.warning("%s failed on a file (%s)", work.task, words)
        raise DocumentUnreadable(UNREADABLE)
    raise REFUSALS[kind](words)


@lru_cache
def document_pool() -> DocumentPool:
    return DocumentPool(get_settings().document_processes)
