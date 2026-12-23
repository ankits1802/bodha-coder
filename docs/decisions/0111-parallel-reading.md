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

## Amended after review

A review of this record on 13 December found the following. Each is fixed with a test.

- **One quota refusal no longer pauses reading for 15 minutes.** `RateLimitPause.strike` counted every refusal,
  also those of reads that were already with the model when the first came back. Sixteen reads refused together
  made sixteen strikes, so the pause ran 60 seconds, then 120, up to 900. A refusal now adds a strike only once the
  pause it meets has run out, or when no strike is counted since a good read. A refusal during a pause queues its
  read for the end of that pause. So sixteen refusals together pause the process 30 to 60 seconds, and the pause
  doubles only when reads are refused again after it. Every refusal, a strike or not, still adds a failure row
  toward the give-up after 12 refusals or 24 hours of [0117](0117-engine-fixes-after-review.md), and any tokens
  the refused read spent are still kept on its analysis. Tests: `tests/services/test_read_retries.py` and
  `tests/api/test_parallel_reading.py` (refusals during a pause, a good read ending the run of strikes, one pause
  shared by every loop of a process).
- **A read asked for again while the model read is set aside.** Signing an addendum (`provider_signing`) sets the
  note to `queued` and adds an analysis while an earlier read may be with the model. The check after the answer
  looked only at a void and the PDF. `place_read` then worked from the note as the session had read it before the
  call (`reading`), wrote `ready` over `queued`, and the note could be approved on the read without the addendum.
  - A read that is kept reloads the note the check locked (`populate_existing`) before it writes, so placement
    works from the note as it is and a change made meanwhile (a patient's age, say) is not written over.
  - It sets the read aside as `superseded` with `READ_AGAIN_WHILE_READ` ("The note was sent to be read again while
    Bodha read it.") when the note has a later analysis that is not `superseded`: queued, running, read or failed.
    Every path that reads a note again (an addendum, a visit type, a payor, a retry, a restore, a replaced PDF) adds
    that analysis in the transaction that queues the note.
  - `provider_signing` reads the note under the row lock its own update takes (`FOR NO KEY UPDATE`, which still lets
    other rows refer to the note) and reloads it, before it adds the addendum and queues the note, so it waits for
    a read being kept and works from the note that read left.
  - The note's own `queued` status is not the sign. A stopped worker hands an older read back by setting the note to
    `queued`; the newer read finishing then would be set aside, and the older one, without the addendum, would
    place the note.
  - The lock order stays analysis, then note.
  Tests: `tests/api/test_reads_asked_again.py` (asked again; a later read running, read or failed; a change made
  to the note meanwhile kept; an addendum signed while the model reads).
- **A failure is recorded only on the claim that failed.** When `AI_JOB_TIMEOUT_SECONDS` cancelled the last commit
  after the database had applied it, the worker recorded a failure on an analysis that had succeeded and queued it
  again. `worker._record_failure` now records the failure only while the analysis is still `running` with this
  claim's `started_at` (`analysis.still_claimed`, the check the answer already used, under the analysis row lock).
  The tokens a failed read spent ([0117](0117-engine-fixes-after-review.md)) are added to the analysis before that
  check, so they are kept even when the failure is not recorded.
  Tests: `tests/api/test_parallel_reading.py` (a read settled, or claimed again by another worker, before its
  failure is recorded).
- **Queue metrics and stale read recovery have slots of their own.** All 17 jobs shared three slots, and an EHR pull
  can hold one for 600 seconds, so `worker_silent` and the recovery of stale reads could wait behind slow jobs.
  Evaluation, queue metrics and stale read recovery now each run in a slot of their own (`OWN_SLOT_JOBS`, one
  connection each), and the other 14 jobs share two slots (`JOB_SLOTS`) of at most two connections each.
  `JOB_CONNECTIONS` stays 2 × 2 + 3 = 7, so the pools, the compose and CI defaults and the connection budget above
  are unchanged. The shared jobs lose a slot: a long EHR pull and a scanned page pass together can hold both for up
  to two minutes, which delays intake polls and reminders, none of which is due to the minute. Rejected: keeping
  three shared slots, which makes 9 connections and so needs the default pool (the api's too) and the worker's task
  pool raised before the release. Test: `tests/services/test_job_slots.py` holds every shared slot and shows the
  three still run.
  Amended by [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) (2026-12-17): an EHR pull pass pulled
  every due practice in turn, up to 10 minutes each, in one slot; it now starts no practice after two minutes, so it
  holds its slot for at most two minutes plus one run.
- **At most two large scans are read at once in a process.** Measured on 13 December with pypdf 7.1.1 and Python
  3.14 (`tracemalloc`, a synthetic 48-page scan of 38.9 MB): counting its pages peaks at 40 MB beyond the file,
  reading the text of every page at 41 MB, and a request body with the PDF inline in base64 at 182 MB. A 9.7 MB scan
  peaks at 45 MB for the request. With the file held, a 40 MB read peaks near 220 MB and a 10 MB read near 55 MB. The
  developer API uploads a PDF over 14 MB through its Files API instead of inline; Vertex sends up to 50 MB inline.
  Sixteen 40 MB reads would need about 3.5 GB beside the 387 MB of code sets, in a 2 GB task. Now the first two
  reading loops of a process (`LARGE_READS_AT_ONCE`) claim any note and the others only notes of at most 10 MB
  (`LARGE_READ_BYTES`, by `notes.file_bytes`; `analysis.claim_next(largest=)`, `worker.largest_read`). A large scan
  waits in the queue instead of holding a claim, and the process peaks near 2 × 220 + 14 × 55 + 390 ≈ 1.6 GB.
  Rejected: a semaphore taken after the claim, which would hold a running read while it waited and spend its
  `AI_JOB_TIMEOUT_SECONDS` waiting. Test: `tests/api/test_parallel_reading.py` (a loop kept from large scans passes
  over one for the next smaller note, and the first two loops take it).
- **Tests that passed without checking their rule.**
  - The answer check is tested with the read claimed again by another worker (running with a new `started_at`), not
    only handed back.
  - The quota tests no longer clear the pause by hand; they step the pause's clock (`RateLimitPause.clock`,
    `tests.timing.SteppedClock`) and check that a good read through `process_one` clears it.
  - The six-hour rule for evaluations is tested after the first tick, either side of six hours
    (`tests/api/test_evaluation_runs.py`).
  - `tests/api/test_auto_assignment.py` tells open notes from notes ever assigned: a coder whose notes were approved
    takes the next note before a coder never given one.
  - The five `exclusive_job` lock tests and the evaluation row-lock test wait at most 10 seconds for the call made
    while the lock is held (`tests.timing.promptly`), so a lock that became blocking fails instead of hanging CI.
- **Other findings of the same review.**
  - `GET /api/insights/visit-levels?value=9999-12` (or `9999-Q4`) was a 500, because the period ends on a day the
    calendar does not hold. `core.calendar.month_bounds` and `quarter_bounds` refuse it as invalid (422). Tests:
    `tests/core/test_calendar.py`, `tests/api/test_visit_level_periods.py`.
  - The inbox test "marks an unread item read when it is opened" failed on slow CI: React ran the effect that
    announces the page's unread count after the click had already announced 0. Opening an item now puts the read
    item and the server's count into the page (`inbox.replace`, `inboxModel.pageWithRead`), so the effect is the
    only place the screen announces the count; Mark all read does the same before it reloads. The test waits for
    the announced 1 before it clicks.
  - The findings on file sizes, PDFs, the code sets an upload can use and automatic assignment are recorded in
    [0114](0114-note-size-assignment-and-cost-alert.md).

## Amended 2026-12-16 by [0133](0133-ten-thousand-notes-and-idle-cost.md)

The reader scales between 0 and `reader_max` tasks on the queue instead of running one task, `reader_count` is gone,
and the worker and the reader run on Fargate Spot. The connection budget above is unchanged at one reader; `reader_max`
checks it against `database_max_connections`.

Amendment (2026-12-17): the reads of a note's fields this read makes, before the review and from a kept transcription after it, hold no connection either: `file_reads.read_files` commits before it asks and keeps what each call spent in a session of its own ([0135](0135-gemini-reads-upload-fields.md)).

Amended 2026-12-23 by [0173](0173-files-that-hold-several-notes.md): two of the worker's reading loops split files that hold several notes. The reader process only reads.
