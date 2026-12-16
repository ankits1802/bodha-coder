# 0136 A stopped worker or reader hands back every read and rule check in flight, with its spend

Date: 2026-12-17

## Context

[0133](0133-ten-thousand-notes-and-idle-cost.md) put the worker and the reader on Fargate Spot and said a SIGTERM
hands every read back to the queue. It did not. `worker.run` gathered the loops with `asyncio.gather`, and SIGTERM
cancelled the gather. The gather finished as soon as its first child was cancelled, `run` returned, and
`asyncio.run` then cancelled every task still running. Each loop's hand-back runs under `asyncio.shield`, which is
a task of its own, so it was cancelled too, before it could commit.

A standalone asyncio model of the loops, run four times on Python 3.14 like the image, measured it:

| Process at the stop | Before: handed back | After: handed back |
|---|---|---|
| worker (`WORKER_ROLE=all`): 2 reads and 1 rule check in flight, 3 idle scheduled jobs | 0 of 3 | 3 of 3 |
| reader: 2 reads in flight, 2 idle loops | 0 of 2 | 2 of 2 |
| reader: 5 reads in flight, hand-backs of different lengths | 1 or 2 of 5 | 5 of 5 |
| the same, SIGTERM sent twice | 0 to 4 of 5 | 5 of 5 |

A read left `running` waited for the stale-read recovery (twice `AI_JOB_TIMEOUT_SECONDS`, 40 minutes) and lost an
attempt; a rule check the same. The hand-back also dropped the tokens of the model calls the read had already made.
And a hand-back that failed with a database error was caught by the loop's own handler (`_read_next`), so the loop
logged it and went on claiming work after the stop.

## Decision

- **A stop event.** SIGTERM sets an `asyncio.Event`. `worker.serve(loops, stopping)` runs every loop as a task and
  waits for the event or for a loop to end. It then cancels each loop once and waits for all of them, at most
  `STOP_SECONDS` (60 s), before `run` returns. A loop that crashed is raised after the others have stopped, so the
  process still exits with an error; a loop that fails while stopping is logged.
- **60 seconds.** A hand-back takes one connection (a pool wait ends after `DATABASE_POOL_TIMEOUT_SECONDS`, 30 s)
  and one row lock. Sixty seconds leaves `asyncio.run` time to cancel what is left inside the 120 s `stopTimeout`.
  A loop still running at 60 s is logged (`had not stopped 60 seconds after the stop`) and its read stays `running`
  for the stale-read recovery.
- **The spend goes back with the job.** `job_control.requeue_interrupted` and `rule_check_runs.hand_back_check` take
  the claim's `started_at`, the replies the metered client kept and the price book. In the transaction that queues
  the job again they add the tokens and cost of those calls (`model_spend.add_unfinished_spend`,
  `add_check_spend`). They change nothing when the row no longer carries that claim, so a hand-back never undoes a
  later claim by another process and never counts a spend twice.
- **A failed hand-back still ends the loop.** The hand-back catches and logs any error (`could not be handed back
  on shutdown`); the cancellation then ends the loop, and the stale recovery queues the job again.

After the change the model's `serve` returned 0.08 to 0.13 s after the stop in every case above. A hand-back that
hung was given up at `STOP_SECONDS`. A scheduled job inside `asyncio.to_thread` did not hold up the hand-backs: `run`
returned at 0.12 s and the process at 1.37 s, when `asyncio.run` had joined the thread.

## Not changed

The two narrow windows in [0133](0133-ten-thousand-notes-and-idle-cost.md)'s risks remain: a stop that lands while
a claim commits, or while a failed read's failure is recorded, leaves the job `running` for the stale recovery.

## Consequences

A Spot interruption, a scale-in or a deploy costs the reads in flight their restart and nothing more: no attempt,
no 40-minute wait, and the spend report keeps the calls already paid for. A worker's idle scheduled jobs end at once;
a job cut off part way is rolled back as before.

Code: `backend/app/worker.py`, `backend/app/services/job_control.py`, `rule_check_runs.py`, `model_spend.py`.
Tests: `backend/tests/api/test_worker_shutdown.py`, `test_job_control.py`, `test_rule_check_runs.py`.
