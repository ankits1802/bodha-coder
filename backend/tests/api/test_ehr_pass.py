from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import EhrPullRun
from app.services import ehr_pull
from app.services.ehr_pull import PULL_EVERY
from tests.api.ehr_helpers import NOW, connected, one_note, poll, pull_again, runs
from tests.builders import Practice
from tests.timing import promptly

HARBOR = {"name": "Harbor", "admin_email": "admin@harbor.example.com"}


async def _last_start() -> datetime:
    async with SessionFactory() as db:
        return await db.scalar(select(func.max(EhrPullRun.created_at)))


async def _pulls(harness, *practices: Practice) -> tuple[int, ...]:
    return tuple([len(await runs(harness, practice)) for practice in practices])


async def test_a_pass_pulls_the_practice_that_waited_longest_first_and_starts_no_other_once_its_time_is_up(
    harness, ehr
):
    lakeside = await connected(harness)
    harbor = await connected(harness, **HARBOR)
    await pull_again(harness, harbor, NOW)
    await pull_again(harness, lakeside, NOW)
    both_due = await _last_start() + PULL_EVERY + timedelta(minutes=1)

    await poll(harness, both_due, seconds=0)
    assert await _pulls(harness, lakeside, harbor) == (1, 2)

    await poll(harness, both_due, seconds=0)
    assert await _pulls(harness, lakeside, harbor) == (2, 2)


async def test_a_run_stopped_by_an_unexpected_error_is_finished_as_failed_and_the_error_is_raised(
    harness, ehr, monkeypatch
):
    practice = await connected(harness)
    one_note(ehr)

    async def broken(shelf, document):
        raise RuntimeError("the shelf broke")

    monkeypatch.setattr(ehr_pull, "take_document", broken)

    with pytest.raises(RuntimeError):
        await pull_again(harness, practice, NOW)

    assert [(run["outcome"], run["reason"]) for run in await runs(harness, practice)] == [("failed", "server_error")]


async def test_a_run_that_outlasts_its_time_is_stopped_and_finished_as_timed_out(harness, ehr, monkeypatch):
    practice = await connected(harness)
    one_note(ehr)

    async def endless(shelf, document):
        await asyncio.sleep(3600)

    monkeypatch.setattr(ehr_pull, "take_document", endless)
    monkeypatch.setattr(ehr_pull, "RUN_STOP_SECONDS", 1)

    assert await promptly(pull_again(harness, practice, NOW)) == 0
    assert [(run["outcome"], run["reason"]) for run in await runs(harness, practice)] == [("failed", "timeout")]
