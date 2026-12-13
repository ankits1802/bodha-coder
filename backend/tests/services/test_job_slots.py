from __future__ import annotations

import asyncio
from contextlib import suppress

from app import schedule
from app.schedule import JOB_CONNECTIONS, JOB_SLOTS, scheduled_jobs
from tests.timing import promptly

SLOW_JOB_SECONDS = 3_600
CONNECTIONS_OF_A_SHARED_JOB = 2
CONNECTIONS_OF_AN_OWN_SLOT_JOB = 1
OWN_SLOT_NAMES = ("evaluation", "queue metrics", "stale read recovery")


async def test_queue_metrics_and_stale_read_recovery_run_while_every_shared_slot_is_held(monkeypatch):
    held, release = asyncio.Event(), asyncio.Event()
    ran = {name: asyncio.Event() for name in OWN_SLOT_NAMES}

    async def slow_job() -> None:
        held.set()
        await release.wait()

    def ran_job(name: str):
        async def job(*_: object) -> None:
            ran[name].set()

        return job

    shared = [(SLOW_JOB_SECONDS, f"slow job {number}", slow_job) for number in range(JOB_SLOTS + 1)]
    monkeypatch.setattr(schedule, "_shared_jobs", lambda deps, settings: shared)
    monkeypatch.setattr(schedule, "evaluation_job", lambda deps: ran_job("evaluation"))
    monkeypatch.setattr(schedule, "report_queue_once", ran_job("queue metrics"))
    monkeypatch.setattr(schedule, "recover_stale_once", ran_job("stale read recovery"))

    tasks = [asyncio.ensure_future(job) for job in scheduled_jobs(None, None)]
    try:
        await promptly(held.wait())
        await promptly(asyncio.gather(*(event.wait() for event in ran.values())))
    finally:
        release.set()
        for task in tasks:
            task.cancel()
        with suppress(asyncio.CancelledError):
            await asyncio.gather(*tasks, return_exceptions=True)


def test_the_jobs_hold_two_connections_a_shared_slot_and_one_for_each_job_with_its_own():
    own = len(OWN_SLOT_NAMES) * CONNECTIONS_OF_AN_OWN_SLOT_JOB
    assert JOB_CONNECTIONS == JOB_SLOTS * CONNECTIONS_OF_A_SHARED_JOB + own == 7
