# 0133 10,000 notes smoke-tested in CI, a copied-text count that no longer grows with the project, and reading on Spot with a reader that follows the queue

Date: 2026-12-16

## Context

The owner asked for the load a 10,000-note project puts on Bodha to be measured and smoke-tested, at no cost, and for
the idle AWS bill to come down. Production ran four Fargate services around the clock on on-demand capacity, each
with a public IPv4 address: `api` (0.25 vCPU, 1 GB), `web` (0.25 vCPU, 512 MB), `worker` and `reader` (0.5 vCPU,
2 GB each). Nothing load-tested a project of that size; the nine hours in OPERATIONS was arithmetic.

Reading the upload path, the worker's claim and the read pipeline at 10,000 notes found:

- **Copied-text checks loaded every note that shared a passage.** A bulk audit project has one provider. A template
  sentence in its notes never reaches the three providers that mark a practice template
  (`passage_index.TEMPLATE_PROVIDERS`), so its cluster stays open, and `copied_text._members` loaded every
  same-provider note in the window that held it into Python. It ran twice a read (the templated time check and the
  copied-text findings), inside the practice's passage lock that every read's write phase waits on: once 60 days of
  a 10,000-note project are read, about 5,000 rows a cluster a read, and the cost grows with the project.
- Reading the queries, no index the measured lists need looked missing: the project queue, its folders and the
  project pages can filter on `ix_notes_project (project_id, service_date)`, the regular queue on
  `ix_notes_regular_work`, and every foreign key a hot path joins on is indexed. No plan was taken at 10,000 notes;
  the load job's p95s are the check, so no migration is added.

## Choice

### A load job in CI

`.github/workflows/ci.yml` gains a `load` job. On the runner it starts Postgres, moto, the API (two processes), a
worker and a reader with production's pools (`AI_WORKERS=16`, 23 and 16 connections), the demo model and the fake
OCR, so it calls no AWS service and no Gemini. `python -m tests.e2e_seed load-day` makes a practice, a coder and a
provider; `tools/load/load_notes.py` creates a bulk audit project over the four whole months before the run, uploads
10,000 synthetic one-page PDFs (`LOADTEST SYNTHETIC`, letters-only made-up names, about 82 visits a day) 25 to a
request as the upload screen does, three requests at a time, waits until two hours after the first upload for every
read, and then times
20 calls of each list. The written limits, at 10,000 notes:

| Measured | p95 under |
|---|---|
| An upload request of 25 PDFs | 30 s, half CloudFront's 60 s origin timeout |
| `GET /api/notes` (project: first page, a lane, by impact, halfway down, a month and a week folder; the practice queue), `/api/notes/batches`, `/api/batches`, both folder lists by month and by week, `GET /api/audits/{id}/notes` (first page, halfway down, a folder), a note | 1.5 s |
| `GET /api/audits/{id}` and `/review`, which aggregate the whole project | 2 s |

The job fails on any upload that fails or holds back a file, any note unread or failed at the end, a queue or
folder count that is not 10,000, fewer than four month folders, or a p95 over its limit. The table goes to the job
summary and, with `timings.json`, to the `load-timings` artifact; the service logs to `load-logs`. The runner has
four shared cores and the demo model answers at once, so its figures are a regression signal for 10,000 notes,
not production latency, and the read rate it prints is Bodha's own pipeline without the model. Production's drain
time stays the model's arithmetic: 10,000 × 100 s ÷ 32 reads at once, about nine hours.

### The copied-text spread in one query

The window, provider, patient and scope rules of a copied passage now run as one `GROUP BY` per read, which returns
for each cluster the notes, the patients, the other patients and the first date among them. Only the patient's own
visits are still loaded, for the carried-forward run. `note_signals` takes that spread; the window edges are tested
against the database in `tests/api/test_copied_text.py`. On a local Postgres 17 copy of the three tables holding a
10,000-note project with three shared passages, the last read's check took 91 ms before (15,000 rows into Python)
and 16 ms after, and it runs twice a read inside the passage lock.

### Reading on Fargate Spot

`worker` and `reader` use the `FARGATE_SPOT` capacity provider (`spot_reading`, default true); `api` and `web` stay
on `FARGATE`. Spot sends SIGTERM two minutes before it takes a task back. The worker already handles that: the
container runs Python as PID 1, `stopTimeout` is 120 seconds, the signal cancels every read, and each cancelled read
is handed back to the queue without spending an attempt (`worker._hand_back`); a read left running by a task that
died is queued again by the stale-read recovery after twice `AI_JOB_TIMEOUT_SECONDS`. Both services keep stop-first
deploys (minimum 0%, maximum 100%) and zone rebalancing off. The capacity provider is expected to change in place,
since the services set `force_new_deployment`, which the AWS provider asks for on a strategy change; the plan must
show an update, not a replacement, before it is applied.

### A reader that follows the queue

The reader leaves the services' `for_each` for its own resource that ignores its task count, with a `moved` block so
the running service is kept. Application Auto Scaling holds it between 0 and `reader_max` tasks with two step
policies on the worker's queue metrics:

- `reader-wanted`: `QueuedAnalyses` above 0 for two one-minute periods. The worker claims within seconds while it has
  a free read, so waiting notes mean its 16 reads are full. One more reader, at most every five minutes.
- `reader-idle`: `QueuedAnalyses + RunningAnalyses` at 0 for 15 one-minute periods. Every reader stops, at most every
  ten minutes. Scaling in only when nothing is read anywhere never cuts off a paid model call.

Missing data triggers neither. Container Insights stays off, so the reference recipe's target tracking on
`RunningTaskCount` was not used. The `reader-down` alarm is removed, because 0 readers is now normal; `queue-stuck`
and `worker-silent` still watch reading, and the worker reads on its own while the reader is at 0.

`reader_max = 0` means no reader. The scaling target is kept at every `reader_max`, so at 0 its maximum is 0 and
Application Auto Scaling, which places the count inside a changed range, stops a reader still running; only the two
policies and their alarms go. (Amended 16 December: removing the target as well left a running reader running for
ever, since OpenTofu ignores the reader's count.)

`reader_max` replaces `reader_count`. Its validation holds the connection arithmetic of
[0111](0111-parallel-reading.md): during a release two api tasks hold 30, the worker 23 and each reader 16, plus one
break-glass session and the 5 RDS reserves, so readers ≤ (`database_max_connections` − 59) ÷ 16. At 79 or 80 that is
one reader, as before; a second needs a larger database or smaller pools.

Releases do not change: `release.sh` updates the reader's task definition and leaves its count to the scaling. A
release that stops reading suspends the reader's scaling first and resumes it afterwards (DEPLOY, Releases that stop
reading).

## What to expect

Monthly, at us-east-1's published Fargate rates ($0.04048 a vCPU-hour, $0.004446 a GB-hour) and $0.005 an hour
for each public IPv4 address, before this change: `api` $14.28, `web` $12.66, `worker` $24.92, `reader` $24.92,
about $77. Fargate Spot is priced up to 70% under on-demand and moves with demand; at 50% to 70% off:

| Service | Before | After |
|---|---|---|
| `worker`, always on, Spot | $24.92 | $10.03 to $14.29 |
| `reader`, Spot, about 90 hours a month of reading | $24.92 | $1.24 to $1.76 |
| `reader`, Spot, reading around the clock | $24.92 | $10.03 to $14.29 |

On an ordinary month that saves about $34 to $39, close to half of the four services' compute and addresses; a
month of reading around the clock still saves about $21 to $30. The scaling alarms and policies cost cents.

## Risks

- **No on-demand fallback.** ECS does not move a Spot service to on-demand when Spot has no capacity. The worker is
  the only task that publishes the queue metrics, recovers stale reads, sends mail, charges and reports chart reads,
  so a worker that cannot start stops all of those until Spot returns. Service events show it; apply with
  `spot_reading = false` to move both reading services back.
- **Interruptions are more frequent than deploys.** Each one restarts reads in flight (handed back, no attempt
  spent) and pauses scheduled jobs for a minute or two. A job cut off part way is exposed exactly as it is to a
  stop-first deploy today, only more often.
- **Two narrow windows leave a read running.** A SIGTERM that lands while the claim commits (before the read's
  `try`), or while a failed read's failure is being recorded, leaves its analysis `running`; the stale-read
  recovery queues it again after 40 minutes. Each window is one database round trip.
- **A reader can start for a short burst.** Two minutes of waiting notes starts one; it then runs at least 15
  minutes after the queue empties.

## Not done

- **Other costs that grow with a project, not changed here.** `passage_index.passage_candidates` reads every
  passage in the practice that shares a fingerprint band before `DISTINCT ON` keeps one a print: 118 ms a read at
  10,000 notes on the same local copy, once a read inside the passage lock. Removing it needs one indexed row a
  distinct print per cluster, a change to the passage index to make with its own tests. `_mark_templates` counts the
  providers of every touched cluster, also inside the lock; the claim query (`job_control.fair_candidates` and its fallback)
  sorts every queued analysis on every claim; `same_visits.visit_held` reads each same-day note's whole analysis
  report for a patient name. Each is a database scan of thousands of rows at 10,000 notes, not a Python load; the
  load job shows whether they need work.
- **Files other builders own.** `worklists.queue_counts` runs six counts per queue call and
  `queue_batches._figures` windows every queue note; both are measured by the load job and left to their owners.
- **The practice's passage lock** serialises the write phase of every read in one practice. It bounds the demo
  model's read rate in CI, not production's, where each read waits about 100 seconds on the model.

## Amends

- [0111](0111-parallel-reading.md): the reader now scales between 0 and `reader_max` instead of running one task,
  `reader_count` is gone, and the worker and the reader run on Fargate Spot.
