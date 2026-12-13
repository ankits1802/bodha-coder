# 0111 Reading many notes at once: no connection held while the model reads, a reader process, and pools sized to what each process can hold

Date: 2026-12-13

## Context

A 10,000-note project took about 35 hours to read. One worker task ran `AI_WORKERS=8` reads at once, and a Gemini
call takes about 100 seconds, so the queue moved by about 290 reads an hour. The owner approved a second process
and more reads per process. Reading the worker end to end at that size found:

- **A connection was held through every model call.** `services.analysis.run_analysis` kept its session and
  transaction open across `deps.review`, so each read held a pooled connection for its full 100 seconds.
  `core.db` built the engine with SQLAlchemy's default pool (5 plus 10 overflow), shared by 8 reads and about 20
  scheduled jobs.
- **Some scheduled jobs that charge money, send mail or claim work had no lock.** Chart reads to Stripe, PayPal
  charges, plan ending notices and the recovery of stale reads could each run in two processes at once. The
  reminder pass relied on row locks inside its services. Rolling deploys already overlap two worker tasks.
- **A quota refusal could fail a note.** A Gemini 429 became `ModelUnavailable`. It was tried twice in the call
  and twice more by the worker, after 30 seconds and after 2 minutes, then failed for good. At 32 reads at once,
  quota refusals become likely. A 429 on a top-up call was stored as a success with failed sections.
- **A pool timeout was not handled.** `sqlalchemy.exc.TimeoutError` is neither the built-in `TimeoutError` nor a
  `DBAPIError`. While claiming, it ended the reading loop and, through `gather`, the process. During a read, it
  failed the note for good.
- `worker.py` stood at 399 lines.

## Choice

### No connection while the model reads

`run_analysis` reads the note, the practice, the texts, the PDF, the billed codes and the review inputs, records
`text_revision` and `context`, and commits, which gives the connection back to the pool. Then the model reads.
Then a new transaction makes three checks before anything is written:

1. It locks the analysis row and checks that the analysis is still `running` with the `started_at` of this claim.
   If not, the recovery loop or a hand-back took it, and another process may have claimed it since. The read then
   rolls back, logs a warning and writes nothing, because the answer belongs to an attempt already settled.
2. It locks the note row and checks that the note is not voided and still holds the PDF that was read
   (`file_sha256`). Otherwise the analysis is set aside as `superseded` with `VOIDED_WHILE_READ` or
   `REPLACED_WHILE_READ` in `error`. Its raw replies, prompt record (naming the PDF it read), model, tokens and
   cost are kept. Its report, findings and `finished_at` are not, and the note is left alone. The API already
   refuses to void a note or replace its PDF while it is `reading`, so this check guards every other path.
3. Otherwise the read is stored exactly as before.

The lock order, analysis then note, is the order `requeue_interrupted` and `fail_attempt` already use.

- **What it changes for billing.** `chart_usage.record_chart_read` used to count any `succeeded` or `superseded`
  analysis as an earlier read. So a superseded analysis that never finished would have kept the note's first real
  read from being billed: a read set aside, or a queued read that a void superseded before a restore. It now counts
  only finished reads. `chart_usages` stays unique by note, so nothing can bill twice.
- **What it changes for note texts.** The text read from a PDF's text layer before the call is now committed even
  when the call later fails. A retried read finds the same text as the note's current text.

### Two roles

`WORKER_ROLE` is `all` (the default) or `reader`. `all` runs `AI_WORKERS` reading loops and every scheduled job.
`reader` runs only the reading loops. The recovery of stale reads stays with the worker. It is now safe in two
processes, but a reader does not need it, because a stopped reader hands its own reads back.

The scheduled jobs moved to `app/schedule.py`. `LAYER_IMPORTS` gains `schedule -> services, adapters, core,
models` and `worker -> schedule`. The read failure policy (`failure_reason`, `PERMANENT_FAILURES`, `retry_delay`,
`rate_limit_delay`) moved to `services.job_control`, so both modules use one home.

### Every scheduled job safe in two processes

| Job | What keeps it to one run |
|---|---|
| Chart reads to Stripe | `exclusive_job` `chart reads to the payment service` (new) |
| PayPal monthly charges | `exclusive_job` `paypal monthly charges` (new); the subscription row lock and PayPal's request id stay |
| Plan ending notices | `exclusive_job` `plan ending notices` (new) |
| Provider reminders: expiries, provider emails, digests | `exclusive_job` `provider reminders` around the pass (new); `SKIP LOCKED` expiries and the per-provider and per-practice locks stay |
| Stale read recovery | `FOR UPDATE SKIP LOCKED`, every read settled in one transaction (new; was a plain select, then a commit per read) |
| Scanned page reading | the per-note `exclusive_job` of [0096](0096-highlights-on-scanned-pdfs.md) and its check under the lock (now tested with the lock held) |
| Evaluation | the run claimed `FOR UPDATE SKIP LOCKED` from `queued` (now tested with the row held); failing stale runs is an idempotent update |
| Intake, email intake, EHR pull, orphan sweep, passage prune, clearinghouse responses | `exclusive_job`, unchanged |
| Daily rounds, digests, provider mail, release notes | transaction-scoped try-locks, unchanged |
| Queue metrics, access-log purge, passage catch-up | a count, an idempotent delete, and indexing under the practice lock, unchanged |

Each new lock has a test that holds it, shows that the job charged, sent or wrote nothing, then releases it and
shows exactly one run.

### Job slots and the pool

The scheduled jobs share `JOB_SLOTS = 3` slots (an asyncio semaphore). A job holds at most two connections: its
session and the guard connection of `exclusive_job`. Evaluation can run for hours, so it has a slot of its own and
holds one connection. A worker's jobs therefore hold at most 3 × 2 + 1 = 7 connections (`JOB_CONNECTIONS`). Queue
metrics are first in line for a slot, and asyncio wakes waiters in order, so a metric waits at most for one running
job.

A reading loop holds at most one connection at a time, and none during the model call. On shutdown the loop closes
its session before handing the read back in a new one. So the hand-back neither waits on the row lock its own
session holds nor needs a second connection.

`DATABASE_POOL_SIZE` (default 5), `DATABASE_MAX_OVERFLOW` (default 10) and `DATABASE_POOL_TIMEOUT_SECONDS`
(default 30) size the pool through `core.db.build_engine`. A process needs `AI_WORKERS` connections, plus 7 when
its role is `all` (`worker.connections_needed`). The worker refuses to start with `PoolTooSmall` when the pool
size plus the overflow is below that. With the defaults, 8 + 7 = 15 = 5 + 10, so compose and CI's browser
journeys start unchanged.

| Process | Tasks | Connections at most |
|---|---|---|
| api | 1, and 2 while a release rolls it | 15 a task (the defaults, unchanged) |
| worker | 1 | 16 reads + 7 for jobs = 23 (`DATABASE_POOL_SIZE=23`, `DATABASE_MAX_OVERFLOW=0`) |
| reader | 1 | 16 reads (`DATABASE_POOL_SIZE=16`, `DATABASE_MAX_OVERFLOW=0`) |

- **Steady:** 15 + 23 + 16 = 54.
- **During a release:** the migrate task (one connection) runs before any service changes, so 55. Then the api
  rolls with two tasks (30), while the worker and the reader each stop before they start (minimum healthy 0%,
  maximum 100%), so 30 + 23 + 16 = 69. One break-glass `psql` session makes 70.
- **The limit:** RDS's default `max_connections` is `LEAST(DBInstanceClassMemory / 9531392, 5000)`, about 80 for
  `db.t4g.micro`'s 1 GiB. Postgres reserves 3 (`superuser_reserved_connections`) and RDS 2
  (`rds.rds_superuser_reserved_connections`) for administrators, which leaves about 75. This is an estimate: the
  owner reads `SHOW max_connections` before the reader starts. OpenTofu's `database_max_connections` (default 80)
  must be at least 75 and puts the new connection alarm at 80% of it (64).

These are upper bounds. A read holds a connection only for its database steps, a second or two of its 100, so the
connections actually used stay far lower. Because the pool is sized to the bound, a pool timeout should not happen.
If one happens anyway (a leak, a slow database), the read is queued again 30 seconds later without spending an
attempt (`postpone_attempt`, `POOL_BUSY_REASON`), and a timeout while claiming is logged and the loop polls again. A
failure to record a failure is logged too, and leaves the read to the recovery loop instead of ending the process.

### Quota refusals

- **The adapter.** `adapters.gemini.is_rate_limited` matches HTTP 429, status `RESOURCE_EXHAUSTED` whatever the
  HTTP code, or a rate-limit error type, also when one is wrapped in another error. Such an error is tried again
  twice in the call, after waits that double with jitter (0.5 to 1 seconds, then 1 to 2), and then raised as
  `ModelRateLimited`, a `ModelUnavailable`.
- **The review.** A top-up call over the quota stops the read, so it is read again, instead of storing the read
  with its sections failed. Other top-up failures still fail only their sections.
- **The worker.** A read refused for the quota goes back to the queue without spending an attempt
  (`postpone_attempt`). It waits `job_control.rate_limit_delay(strikes)`: 60 seconds, doubling with each refusal in
  a row in that process, capped at 15 minutes, times 0.5 to 1 for jitter. Every reading loop of the process pauses
  that long before claiming again (`worker.RateLimitPause`), and the next read that succeeds resets the count. A note
  is never failed for the quota. `analysis_failures` keeps one row for each refusal.
- HTTP 402 (no credits left) stays a permanent failure.

### Infrastructure

- `modules/app` takes `desired_counts` per service: api 1, web 1, worker 1, and the reader from `reader_count`
  (default 1).
- The `reader` service runs the worker image and command (`worker`) with `WORKER_ROLE=reader`. It shares the
  worker's security group, subnets, task role, execution role and secrets, and logs to `/bodha-staging/reader`.
- The worker and the reader get 0.5 vCPU and 2 GB, `AI_WORKERS=16`, and the pool above.
- Services without a load balancer (worker and reader) deploy stop-first, so a release never runs two of either at
  once. The api and web deploy as before.
- `infra/deploy/release.sh` registers and updates `reader` too.
- `modules/watch` adds the reader to the CPU and memory widgets. It adds `bodha-staging-reader-down`, which fires
  when the reader's `AWS/ECS` `CPUUtilization` has fewer than one sample in 10 minutes, with missing data counted as
  breaching; Container Insights is off, so `RunningTaskCount` does not exist. That alarm exists only while
  `reader_count` is above 0. It also adds `bodha-staging-database-connections`.

## What to expect

- 32 reads at once at about 100 seconds each come to about 1,150 reads an hour. 10,000 notes take about 9 hours
  instead of 35, while no other practice has work and the quota allows it.
- The Gemini quota must allow about 20 requests a minute, plus top-ups, and the tokens they carry. When it does
  not, reads pause and wait instead of failing.
- These are estimates from the code and the measured call time, not a load test. `tools/load` can measure them.

## First release

1. CI is green on the commit in the public repository.
2. In a break-glass `psql` session, `SHOW max_connections;`. If it is not 80, set `database_max_connections` to it in
   `production.auto.tfvars`; below 75, stop and size the pools down first.
3. In `infra/tofu/envs/production`, plan and apply with `-var reader_count=0`. This registers new worker and reader
   task definitions on the placeholder image and creates the reader service with no task. It switches the worker to
   stop-first, which restarts the worker once on its current release; reads in flight are handed back. It also gives
   the deploy role the reader service, and adds the dashboard line and the connection alarm. Do not apply while the
   worker is stopped, because apply sets it back to one task. The reader is created at 0 because a task on the
   placeholder image would either not start or run code that ignores `WORKER_ROLE` and every lock above.
4. Push the same commit to the private origin's `main`. `release.sh` registers api, worker, reader, migrate, bootstrap
   and web with the new image and runs the migrate task (no new migration). It then updates api, worker, reader
   (still at 0) and web, and waits until they are stable. The worker now runs 16 reads at once with the locks.
   Run in the other order, `release.sh` stops at `describe-task-definition` for the reader, before the migrations,
   and changes nothing.
5. Apply again without the variable (`reader_count` 1). The reader starts one task on the revision the release
   registered, and its down alarm is created.
6. Check that `/bodha-staging/reader` logs reads and no scheduled job, that `RunningAnalyses` reaches 32 while notes
   wait, and that `DatabaseConnections` stays well under 64.

From then on a release with a migration that needs reading stopped stops both services, the worker and the reader
([DEPLOY.md](../DEPLOY.md#releases-that-stop-reading)). To roll back, apply `reader_count=0` and redeploy the worker
revision the last earlier release registered. Do not re-release an older commit: `release.sh` would copy today's
task definition, `AI_WORKERS=16` included, onto code that holds a connection through every model call and reads only
the default pool of 15.

## Not done

- **No autoscaling.** A second reader task does not fit `db.t4g.micro`: it would add 16 connections, making 85 during
  a release. More reading needs a larger instance first, for example `db.t4g.small` with about 2 GiB, or the api's
  pool sized down.
- **Spend misses set-aside reads.** A read set aside keeps its tokens and cost on the analysis, but HQ's Spend page
  counts finished reads only, so it is left out there.
- **Reads still parse PDFs on the event loop.** PDF text extraction and finding building run on the event loop, as
  before. At 16 reads per task they share 0.5 vCPU, and the CPU widget shows whether that holds.

## Amends

- [0013](0013-postgres-job-queue-no-sqs.md): two tasks now share the queue, the worker and a reader. Neither
  autoscales yet.
- [0016](0016-containers-and-deployment.md): the API image runs a fourth command role, the reader (`worker` with
  `WORKER_ROLE=reader`), and the worker no longer runs as one task alone.
- [0101](0101-large-uploads.md): reading by the model runs 32 notes at once across the worker and the reader, about
  1,150 an hour. A quota refusal no longer fails a note after the retries. Of the levers it named, the second task
  and the higher `AI_WORKERS` are now taken.

## Amended 2026-12-13: an evaluation left running by a stopped worker

A release restarts the worker while an evaluation may be reading, and only queued runs are picked up, so the
interrupted run stayed "running" for six hours and blocked a new one. The worker now fails every run still
marked running on its first evaluation tick after it starts (`schedule.evaluation_job`): worker deployments
stop the old task before the new one starts, and the reader never runs evaluations, so a running run at that
moment has no process left. Later ticks keep the six-hour rule. Tests in `tests/api/test_evaluation_runs.py`.

## Amended 2026-12-13 by [0117](0117-engine-fixes-after-review.md)

A top-up call over the quota no longer stops the read: the first call's sections are kept and the missing ones failed, with the tokens spent recorded. A read the quota refuses fails after 12 refusals or 24 hours (`AI_QUOTA_REFUSALS`, `AI_QUOTA_HOURS`).
