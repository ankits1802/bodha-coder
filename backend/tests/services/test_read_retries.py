from __future__ import annotations

from datetime import timedelta

import pytest

from app import worker
from app.core.config import PoolTooSmall, Settings
from app.services.job_control import LARGE_READ_BYTES, rate_limit_delay, retry_delay
from app.worker import (
    RateLimitPause,
    connections_needed,
    process_loops,
    reading_loops,
    source_loop,
    splitting_loops,
    worker_loop,
)
from tests.timing import SteppedClock


def _settings(**values: object) -> Settings:
    return Settings(_env_file=None, secret_key="k" * 32, s3_bucket="documents", **values)


@pytest.mark.parametrize(
    ("strikes", "jitter", "seconds"),
    [(1, 0.0, 30), (1, 1.0, 60), (2, 1.0, 120), (3, 0.5, 180), (4, 1.0, 480), (5, 1.0, 900), (40, 0.0, 450)],
)
def test_a_read_over_the_quota_waits_twice_as_long_each_time_up_to_fifteen_minutes(strikes, jitter, seconds):
    assert rate_limit_delay(strikes, jitter=jitter) == timedelta(seconds=seconds)


@pytest.mark.parametrize(("strikes", "jitter"), [(0, 0.5), (1, -0.1), (1, 1.5)])
def test_a_quota_wait_refuses_a_strike_count_or_jitter_out_of_range(strikes, jitter):
    with pytest.raises(ValueError):
        rate_limit_delay(strikes, jitter=jitter)


def test_other_failures_are_tried_again_after_thirty_seconds_and_two_minutes_then_given_up():
    assert [retry_delay(attempts, 3) for attempts in (1, 2, 3)] == [timedelta(seconds=30), timedelta(minutes=2), None]


def test_refusals_of_reads_already_in_flight_add_no_strike_to_the_pause_they_meet():
    clock = SteppedClock()
    pause = RateLimitPause(clock=clock)

    assert pause.strike(1.0) == timedelta(seconds=60)
    clock.now += 20
    assert [pause.strike(1.0) for _ in range(15)] == [timedelta(seconds=40)] * 15
    assert (pause.strikes, pause.remaining()) == (1, 40)


def test_a_refusal_after_the_pause_has_run_out_doubles_the_next_pause():
    clock = SteppedClock()
    pause = RateLimitPause(clock=clock)
    pause.strike(1.0)

    clock.now = pause.until
    assert (pause.strike(1.0), pause.strikes) == (timedelta(seconds=120), 2)
    clock.now = pause.until
    assert (pause.strike(0.0), pause.strikes) == (timedelta(seconds=120), 3)


def test_a_refusal_after_a_good_read_is_the_first_strike_again_and_waits_out_the_running_pause():
    clock = SteppedClock()
    pause = RateLimitPause(clock=clock)
    pause.strike(1.0)
    clock.now = pause.until
    pause.strike(1.0)
    pause.clear()

    clock.now += 10
    assert (pause.strike(1.0), pause.strikes) == (timedelta(seconds=110), 1)


def test_every_reading_loop_of_a_process_shares_one_pause_and_only_two_take_large_scans():
    loops = process_loops(None, _settings(worker_role="reader", ai_workers=4))
    try:
        frames = [loop.cr_frame.f_locals for loop in loops]
        assert len({id(frame["pause"]) for frame in frames}) == 1
        assert [frame["largest"] for frame in frames] == [None, None, LARGE_READ_BYTES, LARGE_READ_BYTES]
    finally:
        for loop in loops:
            loop.close()


@pytest.mark.parametrize(("role", "workers", "needed"), [("reader", 16, 16), ("all", 16, 23), ("all", 8, 15)])
def test_a_process_needs_one_connection_a_read_and_the_worker_seven_more_for_its_jobs(role, workers, needed):
    assert connections_needed(_settings(worker_role=role, ai_workers=workers)) == needed


@pytest.mark.parametrize(
    ("role", "workers", "reading", "splitting"),
    [("reader", 16, 16, 0), ("all", 16, 14, 2), ("all", 8, 6, 2), ("all", 4, 3, 1), ("all", 1, 1, 1)],
)
def test_the_loops_that_split_files_come_out_of_the_reads_of_the_worker(role, workers, reading, splitting):
    settings = _settings(worker_role=role, ai_workers=workers)
    assert (reading_loops(settings), splitting_loops(settings)) == (reading, splitting)


def test_the_default_pool_holds_the_default_worker():
    settings = _settings()
    settings.refuse_small_pool(connections_needed(settings))


def test_a_process_refuses_to_start_with_a_pool_smaller_than_what_it_can_hold():
    small = _settings(ai_workers=16, database_pool_size=16, database_max_overflow=6)
    with pytest.raises(PoolTooSmall, match="is 22, below the 23 connections"):
        small.refuse_small_pool(connections_needed(small))
    sized = _settings(ai_workers=16, database_pool_size=23, database_max_overflow=0)
    sized.refuse_small_pool(connections_needed(sized))


def test_an_unknown_worker_role_is_refused():
    with pytest.raises(ValueError):
        _settings(worker_role="scheduler")


def test_a_reader_runs_only_its_reading_loops(monkeypatch):
    monkeypatch.setattr(worker, "scheduled_jobs", lambda deps, settings: pytest.fail("a reader ran a scheduled job"))
    loops = process_loops(None, _settings(worker_role="reader", ai_workers=3))
    try:
        assert [loop.cr_code for loop in loops] == [worker_loop.__code__] * 3
    finally:
        for loop in loops:
            loop.close()


def test_the_worker_runs_its_scheduled_jobs_beside_its_reading_loops(monkeypatch):
    jobs = ["scheduled job"]
    monkeypatch.setattr(worker, "scheduled_jobs", lambda deps, settings: jobs)
    loops = process_loops(None, _settings(worker_role="all", ai_workers=2))
    try:
        assert [loop.cr_code for loop in loops[:2]] == [worker_loop.__code__, source_loop.__code__]
        assert loops[2:] == jobs
    finally:
        for loop in loops[:2]:
            loop.close()
