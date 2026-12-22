from __future__ import annotations

import asyncio
import subprocess
import sys
from collections.abc import Iterator

import pytest

from app.adapters.document_process import DocumentPool, DocumentReaderUnavailable, DocumentsBusy, Work, WorkLimits
from app.adapters.pdf_text import DocumentTooLarge, DocumentTooSlow, DocumentUnreadable
from app.core.deadlines import Deadline
from tests.fakes import NOTE_TEXT, text_pdf
from tests.timing import promptly

LINUX_ONLY = pytest.mark.skipif(sys.platform != "linux", reason="the kernel enforces these limits on Linux")
LONG_TEXT = ("word " * 600_000).encode()
AS_TEXT = {"html": False}
SHORT = Work("page_count", text_pdf(NOTE_TEXT))


def long_work(limits: WorkLimits | None = None) -> Work:
    return Work("text_pdf", LONG_TEXT, AS_TEXT, limits or WorkLimits())


@pytest.fixture
def pool() -> Iterator[DocumentPool]:
    opened = DocumentPool(1)
    yield opened
    opened.close()


async def reads_a_page(pool: DocumentPool) -> bool:
    return (await promptly(pool.run(SHORT))).message["value"] == 1


async def test_a_file_that_takes_longer_than_its_time_is_stopped_and_the_next_file_is_read(pool):
    with pytest.raises(DocumentTooSlow):
        await promptly(pool.run(long_work(WorkLimits(wall_seconds=2))))
    assert await reads_a_page(pool)


async def test_a_request_that_runs_out_of_time_stops_the_file_and_asks_to_try_again(pool):
    assert await reads_a_page(pool)
    with pytest.raises(DocumentsBusy):
        await promptly(pool.run(long_work(), until=Deadline.after(0.5)))
    assert await reads_a_page(pool)


async def test_a_cancelled_read_frees_the_process_for_the_next_file(pool):
    reading = asyncio.create_task(pool.run(long_work()))
    await asyncio.sleep(0.5)
    reading.cancel()
    with pytest.raises(asyncio.CancelledError):
        await reading
    assert await reads_a_page(pool)


@LINUX_ONLY
async def test_a_file_that_uses_up_its_processor_time_is_stopped(pool):
    with pytest.raises(DocumentTooSlow):
        await asyncio.wait_for(pool.run(long_work(WorkLimits(cpu_seconds=1))), timeout=60)
    assert await reads_a_page(pool)


@LINUX_ONLY
async def test_a_file_that_needs_more_memory_than_its_share_is_stopped(pool):
    with pytest.raises(DocumentTooLarge):
        await asyncio.wait_for(pool.run(long_work(WorkLimits(memory_mb=2))), timeout=60)
    assert await reads_a_page(pool)


async def test_a_file_the_reader_refuses_keeps_the_same_process(pool):
    assert await reads_a_page(pool)
    process = pool._idle[0].child.pid
    with pytest.raises(DocumentUnreadable, match="not a readable PDF"):
        await pool.run(Work("page_texts", b"not a pdf"))
    assert pool._idle[0].child.pid == process


async def test_a_reader_that_cannot_start_is_a_passing_failure_and_not_the_files_fault(pool, monkeypatch):
    monkeypatch.setattr("app.adapters.document_process.WORKER_MODULE", "app.adapters.no_such_module")
    with pytest.raises(DocumentReaderUnavailable):
        await promptly(pool.run(SHORT))


async def test_the_reading_process_is_given_none_of_the_apps_secrets(pool, monkeypatch):
    started: list[dict[str, str]] = []
    opened = subprocess.Popen

    def watched(*args, **options):
        started.append(options["env"])
        return opened(*args, **options)

    monkeypatch.setattr("app.adapters.document_process.subprocess.Popen", watched)
    assert await reads_a_page(pool)
    assert len(started) == 1
    assert not {"SECRET_KEY", "DATABASE_URL", "MFA_ENCRYPTION_KEY"} & set(started[0])
