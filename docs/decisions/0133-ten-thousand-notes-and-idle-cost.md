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
  the load job's p95s are the check, so no migration is added. The load job's first run then failed the bulk audit
  folder lists, and their plans were taken: see [Bulk audit lists at 10,000 notes](#bulk-audit-lists-at-10000-notes),
  which adds migration 0058.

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

`reader` uses the `FARGATE_SPOT` capacity provider (`spot_reading`, default true); `api`, `web` and `worker` stay
on `FARGATE`. The worker went to Spot with the reader first and came back before release: it alone publishes the
queue metrics the reader scales on, recovers stale reads, sends mail, charges and reports chart reads, and ECS has no
on-demand fallback when Spot has no capacity, so one shortage would stop all of that and leave no signal to start a
reader. Spot sends SIGTERM two minutes before it takes a task back. The reading loop already handles that: the
container runs Python as PID 1, `stopTimeout` is 120 seconds, the signal cancels every read, and each cancelled read
is handed back to the queue without spending an attempt (`worker._hand_back`); a read left running by a task that
died is queued again by the stale-read recovery after twice `AI_JOB_TIMEOUT_SECONDS`. Both services keep stop-first
deploys (minimum 0%, maximum 100%) and zone rebalancing off. The capacity provider is expected to change in place,
since the services set `force_new_deployment`, which the AWS provider asks for on a strategy change; the plan must
show an update, not a replacement, before it is applied.

Amended by [0136](0136-a-stop-hands-back-every-read-and-check.md) (2026-12-17): the signal did not hand the reads
back. It cancelled the gathered loops, `run` returned at once, and `asyncio.run` cancelled the shielded hand-backs
before they committed. SIGTERM now sets a stop event; `worker.serve` cancels each loop once and waits up to 60 s for
every hand-back, which also keeps the spend of the calls already made.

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

### Bulk audit lists at 10,000 notes

The load job's first run, 20 calls each on 10,000 notes of one project:

| Call | p95 in CI | Limit |
|---|---|---|
| `GET /api/audits/{id}/notes/folders`, by month and by week | 2.8 to 3.3 s, failed | 1.5 s |
| `GET /api/audits/{id}/notes`, first page | 1.30 to 1.42 s | 1.5 s |
| `GET /api/audits/{id}` | 0.35 to 0.39 s, 1.5 to 1.9 s while reading | 2 s |
| a folder page, the page at offset 5,000 | about 170 ms | 1.5 s |

Production is a `db.t4g.micro`, and the project page asks for its detail every 5 seconds while a project is read.

**What the plans showed.** On a local Postgres 17 with the load job's project (10,000 notes, every one `ready`), the
time was not spent reading rows: it was LLVM compiling the query. `audit_rows` looked up each note's verdict, uploaded
billed level, coder level, added modifier and both Medicare prices as correlated subqueries, which Postgres costs once
per note. The folders query was estimated at 2.05 million and crossed `jit_inline_above_cost` and
`jit_optimize_above_cost` (500,000): JIT took 3,510 ms of its 3,569, while every price subquery was never executed.
The first page (448,000) took only JIT's cheap tier, 93 ms of 149; the page at offset 5,000 (720,000) took it all,
1,133 ms of 1,199; the detail's grouped figures (1.09 million) 1,081 of 1,130. With `jit` off the same folders
query ran in about 250 ms. The page at offset 5,000 passed in CI only because the load job times it right after the
first page and both are one prepared statement (the offset is a parameter): it ran on the generic plan below.

Two more costs came to light once that was gone:

- **Generic plans.** asyncpg prepares every statement, and from the sixth call on a pooled connection Postgres may
  keep a generic plan when its estimate is lower. For these rows the generic estimate is one note: `status <> $n`
  reads as no rows when every note shares one status, and a folder's dates as 0.5%. The old query happened to run
  that plan in about 140 to 330 ms, which is why CI's later calls passed; the joined query below, planned for one
  note, rescanned the latest billed codes for each note and took 3.7 to 8.9 s.
- **Parameters sent each call.** The price table's four arrays of 516 values were bound on every call; on the local
  machine that doubled the folders statement as the client saw it (86 ms against 44 ms on the server).

**What changed** (`audit_rows`, `audit_prices`, `audit_verdicts`, `audit_notes`, `visit_patterns`; results unchanged):

1. Each lookup is a join: the latest uploaded billed codes and the latest verdict as `DISTINCT ON` subqueries,
   the first E/M line of the billed codes by `jsonb_path_query_first`, the E/M family and rank and the Medicare
   prices as joins to two small tables of constants. With the index of 6, no list's plan is costed over 42,000,
   so none is compiled.
2. The family, rank and price joins run over the audited notes only; every other note takes its level group.
3. The coder level is a left join Postgres drops when a query does not read it (the folders, the figures), and the
   added modifier an `EXISTS` evaluated after a page is cut.
4. Every read of these rows sets `plan_cache_mode` to `force_custom_plan` for its transaction first
   (`audit_rows.plan_with_values`), so each call is planned with its project and dates, about 2 ms.
5. The price and place arrays are written into the statement (`audit_prices.inline_array`); a call binds only its
   project, dates and filters.
6. Migration 0058 adds `ix_suggestions_analysis_kind` on `suggestions (analysis_id, kind) INCLUDE (code_before,
   code_after, action)`, built `CONCURRENTLY`, so the visit finding and the added modifier are read from the index
   instead of the wide suggestion rows (on the mixed copy below the table is 475 MB at 330,000 rows, past a
   `db.t4g.micro`'s 1 GB of memory; the index is 29 MB). It took the page at offset 5,000 from an estimated 155,000 to
   162,000, still compiled, to 33,000 to 42,000, and from 140 to 226 ms to 60 to 109 ms.
7. Patients seen often are looked up by the pairs of name words a match must share, not by any shared word: the
   detail's grouping of 10,000 visits fell from about 140 ms to about 55 ms, and 16,000 random visit sets group
   exactly as before.

Every list and figure was compared with the old code's on a mixed copy before each change was kept: 9,900 live
notes with unread, failed, voided, audited (several verdicts, other families, unpriced), coder levels imported twice,
modifiers, second billed revisions and patients seen often, beside 30,000 notes of regular work; 327 results, every
column, no difference. `tests/api/test_audit_mixed_project.py` checks the same cases on a small project against
values worked out by hand.

**Measured** on the load job's project, 20 calls each in a row through the services on one pooled connection,
local Postgres 17 on Docker, before (release-1216 at ef36d733, without the index) and after, back to back; median
(calls 1 to 5; calls 6 to 20). Cases that are one prepared statement are not independent: the page at offset 5,000
follows the first page, so its "before" is the old generic plan from its first call.

| Call | Before | After |
|---|---|---|
| Folders by month | 217 ms (3,346; 172) | 51 ms (50; 52) |
| Folders by week | 200 ms (3,435; 183) | 53 ms (54; 53) |
| Notes, first page | 191 ms (260; 190) | 69 ms (72; 68) |
| Notes at offset 5,000 | 196 ms (201; 194) | 78 ms (72; 82) |
| Notes in a month folder | 108 ms (198; 103) | 40 ms (46; 39) |
| Notes billed higher | 181 ms (2,333; 178) | 73 ms (67; 74) |
| Folders billed higher | 177 ms (3,671; 167) | 50 ms (50; 50) |
| Project detail | 369 ms (1,662; 353) | 161 ms (160; 162) |

On the mixed copy, with three times as many regular notes beside the project: folders 815 ms before (4,778 for the
first five calls), 96 ms after; first page 335 to 118 ms; offset 5,000 342 to 124 ms; detail 924 to 268 ms, of which
about 60 ms is the practice's 99310 share over its 30,000 regular notes. EXPLAIN (ANALYZE) after, on the load
job's project: folders 44 ms (cost 12,300), first page 52 ms (12,990), offset 5,000 60 ms (41,800), billed higher
54 ms (12,300), detail figures 61 ms (12,960), no JIT in any.

**For infra.** Postgres's own default turns `jit` on, as in CI's database, where the lists crossed it. RDS's
`postgres17` parameter family already defaults it to 0, so production was not slowed this way. The parameter group
now sets `jit = 0` itself (`infra/tofu/modules/data/database.tf`; a dynamic parameter, no restart), so production
keeps it off whatever the family default becomes; nothing in Bodha gains from it.

## What to expect

Monthly, at us-east-1's published Fargate rates ($0.04048 a vCPU-hour, $0.004446 a GB-hour) and $0.005 an hour
for each public IPv4 address, before this change: `api` $14.28, `web` $12.66, `worker` $24.92, `reader` $24.92,
about $77. Fargate Spot is priced up to 70% under on-demand and moves with demand; at 50% to 70% off:

| Service | Before | After |
|---|---|---|
| `worker`, always on, on-demand | $24.92 | $24.92 |
| `reader`, Spot, about 90 hours a month of reading | $24.92 | $1.24 to $1.76 |
| `reader`, Spot, reading around the clock | $24.92 | $10.03 to $14.29 |

On an ordinary month that saves about $23, close to a third of the four services' compute and addresses; a month of
reading around the clock still saves about $11 to $15. The scaling alarms and policies cost cents.

## Risks

- **No on-demand fallback for the reader.** ECS does not move a Spot service to on-demand when Spot has no capacity.
  A reader that cannot start leaves the worker reading alone, 16 at a time, until Spot returns. Service events show
  it; apply with `spot_reading = false` to move the reader back.
- **Interruptions are more frequent than deploys.** Each one restarts the reader's reads in flight (handed back, no
  attempt spent), exactly as a stop-first deploy does today, only more often. Scheduled jobs run on the worker and
  are not interrupted.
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
  `reader_count` is gone, and the reader runs on Fargate Spot.
