# Operations

Runbooks for a Bodha Assure deployment on AWS as described in [DEPLOY.md](DEPLOY.md). Every action
that touches PHI is done through the app where possible, so it lands in the access log. When a
runbook needs SQL, select ids, statuses and times only, never names, text or documents, and note the
session in the incident record.

## Where to look

| What | Where |
|---|---|
| API requests | log group `/bodha-staging/api`, logger `bodha.access` (AWS names keep the `bodha-staging` prefix: [DEPLOY.md](DEPLOY.md#what-opentofu-builds-today)) |
| Worker | log group `/bodha-staging/worker` (reads and every scheduled job) |
| Reader | log group `/bodha-staging/reader` (reads only, [0111](decisions/0111-parallel-reading.md)) |
| Web, migrations, bootstrap | log groups `/bodha-staging/web`, `/bodha-staging/migrate`, `/bodha-staging/bootstrap` |
| Alarms | the `bodha-staging-alerts` topic emails `alert_email`; the `bodha-staging` CloudWatch dashboard; `bodha-staging-costly-note` when a reading takes a note's model cost past 20 cents (Costly notes, below); `bodha-staging-schema-fallback` when Gemini refuses the answer format (below) |
| Queue | metrics `BodhaCoder/QueuedAnalyses` and `BodhaCoder/RunningAnalyses` (statistic Maximum) |
| Load balancer | ALB metrics per target group: `HTTPCode_Target_5XX_Count`, `TargetResponseTime`, `UnHealthyHostCount` |
| Readiness | `curl -fsS https://www.bodhaai.co/api/health/ready` |
| Email intake function | log group `/aws/lambda/bodha-staging-ses-intake`, one `ses intake` line per message (message id and recipient count) |
| Email intake outcomes | each practice's Settings, Setup, Automatic intake, Received; `intake_messages` for SQL |
| Error tracking | the Sentry projects, when `SENTRY_DSN` and `WEB_SENTRY_DSN` are set ([DEPLOY.md](DEPLOY.md#error-tracking-sentry)); events carry the release (`APP_VERSION`) and exception types and frames only |

CloudWatch Logs Insights:

```
fields @timestamp, level, logger, message, route, status, duration_ms
| filter request_id = "<id from the X-Request-ID response header>"
| sort @timestamp
```

```
filter logger = "bodha.access"
| stats count() as requests, sum(status >= 500) as errors, pct(duration_ms, 95) as p95 by route
| sort errors desc
```

```
filter level = "ERROR"
| fields @timestamp, logger, message, error.type, error.causes.0
| sort @timestamp desc
```

For SQL, run the `bodha-staging-break-glass` task (`postgres:17.12-trixie` from ECR Public, defined by OpenTofu) in
the task subnets with the worker's security group, and open `psql` in it:

```
aws ecs run-task --cluster bodha-staging --task-definition bodha-staging-break-glass --launch-type FARGATE \
  --enable-execute-command --network-configuration "awsvpcConfiguration={subnets=[<task subnets>],securityGroups=[<worker security group>],assignPublicIp=ENABLED}"
aws ecs execute-command --cluster bodha-staging --task <task id> --container psql --interactive --command psql
```

`psql` signs in as `bodha_breakglass` with `sslmode=verify-full` against the region's RDS certificates; the
password comes from `bodha/staging/break-glass-database-password`. The task stops itself after an hour; stop it
sooner when done. Everything shown in the session is logged to `/bodha-staging/break-glass` and every statement
`bodha_breakglass` runs to the database log, both kept seven years and treated as PHI. The
`bodha/staging/database-url` secret holds the schema owner `bodha_app`: use it only for the maintenance runbook
below, in the same task, with `--command "env -u PGPASSWORD psql --username=bodha_app --password"` and the
password from that secret typed at the prompt.

### Break-glass SQL, once

After the first apply that loads pgaudit, reboot the database at a quiet time (about a minute without the
database): `aws rds reboot-db-instance --db-instance-identifier bodha-staging`, then wait for `available`.
`aws rds describe-db-instances` must show the parameter group `in-sync`. Then, in a break-glass session as
`bodha_app` (above):

```
create extension if not exists pgaudit;
create role bodha_breakglass login in role bodha_runtime;
alter role bodha_breakglass set pgaudit.log = 'all';
\password bodha_breakglass
```

At the `\password` prompt paste the value of `bodha/staging/break-glass-database-password` (psql sends only its
hash). `bodha_breakglass` holds what `bodha_runtime` may do and nothing more, and cannot turn its own auditing off.
To undo pgaudit, first run `drop extension pgaudit;` as `bodha_app` in a break-glass session, because the
extension's event triggers call the preloaded library; then set `shared_preload_libraries` back to
`pg_stat_statements` in `modules/data/database.tf`, apply and reboot again.

## Production canary

`.github/workflows/canary.yml` runs every night at 08:17 UTC once the repository variable
`CANARY_ENABLED` is `true` (set it after the canary accounts and secrets below exist), and at any time from
Actions, production canary, Run workflow, in `CHARTMATE-APP/bodha-coder` only, in the `production`
environment. It checks
`/api/health/ready` on both hosts, signs in on `https://www.bodhaai.co` and `https://admin.bodhaai.co`
as two canary accounts, and opens Today, Insights, the Settings tabs, Account and Help, then the HQ
overview, practices, organizations, activity, spend, team and demo requests. It sends no request that
changes anything beyond signing in, and fails if the app tries to ([0050](decisions/0050-browser-journeys-and-production-canary.md)).
A failed run fails the workflow, and GitHub emails it to whoever last changed the schedule; keep Actions
failure emails on for that account. It keeps no trace or screenshot, so read the step that failed in
the run log. CI rehearses the same walk against its own stack on every run, so a failure at night
points at production or the canary accounts rather than the script.

### Set it up after merge

1. **Practice canary.** In HQ, Practices, Add practice: name `Bodha Canary`, plan Professional, a
   few seats, admin `Bodha Canary` with an address you read, for example `canary-practice@bodhaai.co`.
   A practice HQ adds has no renewal date, so its plan never ends; keep it so. Never add providers,
   upload notes, invite anyone or take payments in it, so its Today stays empty and opening it reads no
   patient record.
2. Open the invitation, set a long generated password, and at "Set up two-step verification" copy the
   **Setup key** (32 characters; drop the spaces). Add it to an authenticator too, enter the code, and
   keep the recovery codes in the owner's password manager. When the tour opens, Skip it, so the canary
   never meets it.
3. **HQ canary.** In HQ, Team, invite `Bodha Canary <canary-hq@bodhaai.co>` (or
   `python -m app.scripts.invite_hq "Bodha Canary <canary-hq@bodhaai.co>"`). Set its password on the
   admin host, copy its Setup key the same way, keep its recovery codes, and Skip the tour. HQ has one
   role, so this account can do anything HQ can: its secrets are owner credentials.
4. **GitHub.** In `CHARTMATE-APP/bodha-coder`, Settings, Environments, `production`, add the secrets:

   | Secret | Value |
   |---|---|
   | `CANARY_PRACTICE_EMAIL` | the practice canary's email |
   | `CANARY_PRACTICE_PASSWORD` | its password |
   | `CANARY_PRACTICE_TOTP_SECRET` | its Setup key, without spaces |
   | `CANARY_HQ_EMAIL` | the HQ canary's email |
   | `CANARY_HQ_PASSWORD` | its password |
   | `CANARY_HQ_TOTP_SECRET` | its Setup key, without spaces |

   Optional environment variables `CANARY_SITE_URL` and `CANARY_ADMIN_URL` point it at other hosts
   (defaults `https://www.bodhaai.co` and `https://admin.bodhaai.co`). The environment must let the
   default branch deploy (its deployment branch rule allows `main` only), and it must not require a reviewer, or
   every night's run waits for one.
5. Run it once from Actions and check that both sign-ins pass.

### When it fails

- **Readiness**: follow "Where to look"; the readiness answer names the failing check (database or
  storage).
- **Sign-in**: "Email or password is not correct" means a secret is stale or the account was blocked;
  a refused code means the Setup key secret is wrong or two-step was reset (copy the new key). Two runs
  within the same 30 seconds share a code and the second is refused; run it again.
- **A page heading** that never shows: open that page as the canary and read the error.
- **"refused"** in the failure lists a request the app tried to send on its own (for example a tour
  that opened after a new tour version): sign in as that canary once by hand, Skip the tour, and run it
  again.

Each run writes only what a sign-in writes: rate-limit rows, a `signed_in` event per account with its
access-log or activity mirror, a session, and the last-active and last-code stamps. The canary never
signs out, so each run's sessions stay refreshable for 7 days unused like any other
([0063](decisions/0063-longer-sign-in.md)); they show under the canary accounts' signed-in devices.

## Gemini is out of credits or over quota

Symptoms: notes land in Failed with "The Gemini account has no credits left (HTTP 402)." (no retry)
or "Gemini … failed after retries (…)" (an outage: tried `AI_MAX_ATTEMPTS` times, 30 seconds and 2 minutes
apart, then failed). A quota refusal does not spend an attempt: the worker and reader logs show `met the model's
quota; reads pause` warnings, each process pauses its reads for 60 seconds, doubling each time reads are refused
again after a pause has run out (reads refused together count once), up to 15 minutes, and the note is queued again
without spending an attempt ([0111](decisions/0111-parallel-reading.md)), until it has been refused
`AI_QUOTA_REFUSALS` (12) times or for `AI_QUOTA_HOURS` (24): then it fails with
"The model's quota kept refusing this read; read it again once the quota allows."
([0117](decisions/0117-engine-fixes-after-review.md)). Tokens a refused or cut answer spent are kept on its analysis.
`QueuedAnalyses` climbs while `RunningAnalyses` stays low, and
the queue-stuck alarm may fire while every read is paused.

1. In the Google Cloud console for the project that holds the key in `bodha/staging/gemini-api-key`
   (production runs the Developer API today) or, on Vertex AI, the production project, check billing
   (credits, budget, payment method) and the quotas for the model in `GEMINI_MODEL` (requests and tokens
   per minute).
2. Restore credits, or raise the quota. Reading 32 notes at once needs about 20 requests a minute plus
   top-ups. Until the quota is raised, the pauses keep reads inside it on their own; to stop the refusals,
   set `reader_max = 0` and apply: the scaling target stays with a maximum of 0, so Application Auto Scaling stops
   every reader; the worker alone reads 16 at once.
3. When calls succeed again, notes that were still queued are read on their own. Failed notes are
   retried from each practice's queue (the Failed filter, then Retry), which records who retried
   them. Tell affected practices through HQ.

## Reads time out

Symptoms: notes land in Failed with "Gemini generate_content failed after retries (TimeoutError)."; the
worker and reader logs show `model call generate_content attempt 1 of 3 failed (TimeoutError); retrying` (logger
`app.adapters.gemini_failures`), and `analysis_failures` gains rows with that error.

The limits ([0124](decisions/0124-reading-reliability.md)):

- One Gemini call may take `GEMINI_TIMEOUT_SECONDS` (180 s). A call that times out is tried once more and a
  second timeout ends it; other transient errors (429, 5xx, connection errors) are tried up to twice more, 0.5 to
  1 s and then 1 to 2 s later.
- One read may take `AI_JOB_TIMEOUT_SECONDS` (1200 s). A read makes the bundled call and at most one top-up, so its
  calls take at most 2 × (2 × 180 + 1) = 722 s, leaving 478 s for the PDF, the note text and the database.
- A read that ends in timeouts, or is cut at the read limit, is read again 30 seconds and then 2 minutes later,
  and fails after `AI_MAX_ATTEMPTS` (3). A note whose every call times out fails after about
  3 × 361 + 30 + 120 = 1,233 s, about 21 minutes.

1. Look at the note. A scanned PDF without a text layer (no stored note text) makes Gemini transcribe every page
   in the same call as the review, the slowest kind of read; so do notes with many pages.
2. Read again (the note's Read again, or the Failed filter and Retry) adds a new analysis with every attempt and
   the current limits; nothing carries over from the failed read.
3. If one kind of note keeps timing out, raise both limits together and keep `AI_JOB_TIMEOUT_SECONDS` at least
   four times `GEMINI_TIMEOUT_SECONDS` plus room for the PDF. The task definitions set neither today (the defaults
   in `backend/app/core/config.py` apply): add both to `reading_environment` in
   `infra/tofu/modules/app/tasks.tf` and apply.

## Gemini refuses the answer format

The same alarm counts `Gemini refused the request to read a file (HTTP 400 …)` (logger `bodha.file_reads`, error): the
read of an uploaded or arriving file's fields is not sent again without its schema, so the file went on unread. A file
of more than one page that came by email, folder or EHR then waits in Files to split. A fault in the request is fixed by
a release; a 401, 402, 403 or 404 is the Gemini account or key.

Symptoms: the `bodha-staging-schema-fallback` alarm emails the alerts topic (metric `BodhaCoder/SchemaFallbacks`,
counted from the api, worker and reader log groups), and those logs show
`Gemini schema-constrained call failed (HTTP 400 INVALID_ARGUMENT: <Gemini's message>); retrying once without the
schema` (logger `app.adapters.gemini`, warning). The line carries the HTTP code, Gemini's status and Gemini's
message on one line (at most 1,000 characters), never the prompt or the note. Only a 400 whose message names the
schema is sent again: reads still finish, the call goes once more without the response schema, and that call's
entry in `analyses.generation` has `schema_applied` false. The refused call costs time, not tokens. Any other 400
fails the call ("Gemini rejected generate_content (HTTP 400)"), a 500 after its tries fails it as unavailable (the
read is tried again as its next attempt), and a request the SDK refuses before sending logs `Gemini
generate_content was refused by the SDK before it was sent (…)` as an error with the fields and error types and
fails the read for good ("Gemini generate_content was refused before it was sent (ValidationError)."): that is a fault in `ai/bundle.bundle_schema` or the adapter, fixed by a release.

1. Count the reads that ran without the schema, by day:

   ```
   select date_trunc('day', finished_at) as day,
          count(*) filter (where generation->'calls'->0->>'schema_applied' = 'false') as unconstrained,
          count(*) as reads
   from analyses
   where finished_at > now() - interval '7 days' and generation is not null
   group by 1 order by 1;
   ```

2. Read Gemini's message in the worker and reader log groups:

   ```
   filter logger = "app.adapters.gemini" and message like /schema-constrained call failed/
   | fields @timestamp, message
   | sort @timestamp desc
   ```

   A message naming a schema path (`response_schema.properties[...].enum[0]: cannot be
   empty`) is a rule of Google's structured output that `ai/bundle.bundle_schema` breaks: fix the schema, add the
   rule to `tests/ai/test_answer_format_limits.py`, release. A message about the schema's size or states is its
   complexity: fewer enum values, optional properties or nesting levels in the parts it names.
3. The alarm clears itself after five minutes with no fallback. Failed reads of the other kinds show their reason
   in the Failed list; Read again once the cause is fixed.

## Demo model backend

`GEMINI_BACKEND=demo` makes the worker answer every review with canned findings instead of calling
Gemini (model `bodha-demo`, zero tokens), so the whole flow runs on synthetic notes without credits.
The outcome of a note (matches, billed too high, billed too low, CDI query, audit risk) follows from
the SHA-256 of its PDF, or of its text when the PDF has a text layer; a note that carries a signed
addendum reads as matching. The API and the worker refuse to start with it when `APP_ENVIRONMENT` is
`production`, which is also the value when `APP_ENVIRONMENT` is not set. Never set it on a
deployment that holds real patient documents: its findings are not a review.

## A practice uploads thousands of notes

A backfill (one provider's years of notes, 1,000 to 5,000 at once) is expected ([0101](decisions/0101-large-uploads.md)).
The screen sends page one 20 files a request and the notes 25 a request, so the API sees a few hundred small
requests, each one `previewed uploads` or `uploaded notes` row in the access log. A request with more than 100
files is a 400 and one over 100 MB a 413; the screen never sends either, so seeing them means another client.

What follows in the queue:

- `QueuedAnalyses` jumps by the number of notes. The worker reads 16 at once (`AI_WORKERS=16`); after two minutes
  of waiting notes the `reader-wanted` alarm starts the reader on Fargate Spot, about a minute later it reads 16
  more, and it stops after 15 minutes with nothing queued or read ([0133](decisions/0133-ten-thousand-notes-and-idle-cost.md)).
  At about 100 seconds a read ([0111](decisions/0111-parallel-reading.md)) the queue then falls by about 19 a
  minute: 1,000 notes take about an hour, 10,000 about nine hours (10,000 × 100 s ÷ 32). The model sets that
  figure: the `load` job in CI uploads and reads 10,000 synthetic notes on the demo model on every push, and its
  summary shows the upload time, the read rate without the model and the p95 of the lists at that size
  ([tools/load/README.md](../tools/load/README.md)). The queue-stuck alarm stays quiet while reads run.
  Scans over 10 MB are read two at a time in each process, so a backfill of large scans moves slower and its notes
  wait queued while smaller notes are read.
- Other practices are not held up: each free worker takes the oldest due read of the practice with the fewest
  reads running, so a second practice with work gets about half of the reads until it is caught up.
- To see the backlog by practice:

  ```
  select n.practice_id, a.status, count(*) from analyses a join notes n on n.id = a.note_id
  where a.status in ('queued', 'running') group by 1, 2 order by 1, 2;
  ```

- To finish sooner, a higher `reader_max` or `AI_WORKERS` needs a larger database first: the
  `db.t4g.micro` has room for one worker and one reader at 16 reads each, every read needs a connection of
  its own (DEPLOY, Database), and `reader_max` refuses more readers than `database_max_connections` holds. Keep `(worker + readers) × AI_WORKERS` inside the Gemini quota (requests and
  tokens per minute); a quota refusal pauses reads instead of failing notes. While page one of thousands of files is read the API task
  (0.25 vCPU) is busy for several minutes; 0.5 vCPU in `infra/tofu/modules/app/tasks.tf` is the lever if other
  practices notice it.

## Notes stuck queued

Symptoms: `QueuedAnalyses` above zero and not falling, the queue-age alarm, notes showing as
queued for more than a few minutes.

1. Check the worker and reader services: running counts, recent stops and events (`aws ecs describe-services`), and
   their last log lines. A reader at 0 tasks is normal while nothing waits; with notes waiting more than a few
   minutes it should be running: `aws application-autoscaling describe-scaling-activities --service-namespace ecs
   --resource-id service/bodha-staging/reader` shows why not. Reader events saying Spot has no capacity mean
   `spot_reading = false` and apply. A task that stops at start usually lacks a secret, cannot reach the database, or
   was refused by its pool check (`DATABASE_POOL_SIZE plus DATABASE_MAX_OVERFLOW is …`: the pool is smaller
   than `AI_WORKERS` and the job slots can hold).
2. If `RunningAnalyses` is zero and the worker or reader is running, look for repeated `ERROR` lines: a
   database outage or a Vertex AI outage stops reads; follow the RDS console or the Gemini runbook. `met the
   model's quota; reads pause` warnings mean the reads wait for the quota (the Gemini runbook).
3. Check whether the queue is only waiting: a read that failed for a transient reason is queued
   again 30 seconds, 2 minutes or 10 minutes later, and those are not counted until due.

   ```
   select status, count(*), min(requested_at), max(attempts)
   from analyses where status in ('queued', 'running') group by status;
   ```

4. Restart the worker or the reader with
   `aws ecs update-service --cluster bodha-staging --service <worker or reader> --force-new-deployment`.
   If the backlog is real demand, see A practice uploads thousands of notes, above, before adding reads.

## Notes stuck reading

Symptoms: notes show "reading" for longer than `AI_JOB_TIMEOUT_SECONDS` (20 minutes by default).

1. A read is cut off after `AI_JOB_TIMEOUT_SECONDS` and retried. A worker or reader that is stopped normally
   (SIGTERM, a deploy, a Spot interruption) hands its reads and rule checks back to the queue within 60 seconds,
   without spending an attempt (`handed back to the queue on shutdown` in its log). A read whose task died,
   whose hand-back failed (`could not be handed back on shutdown`), or whose failure could not be recorded
   (`a read could not be finished or recorded`), is found by the recovery loop once it has run for twice the
   timeout, and queued again (or failed after `AI_MAX_ATTEMPTS`). Waiting 40 minutes usually resolves it.
2. If it does not, the recovery loop is not running: it runs in the worker only, not the reader, so check
   that the worker task is up and logging.

   ```
   select id, note_id, attempts, started_at from analyses
   where status = 'running' and started_at < now() - interval '40 minutes';
   ```

3. A note marked reading with no queued or running analysis is an inconsistency: set it to failed
   (`update notes set status = 'failed' where id = '<note id>' and status = 'reading'`) so the
   practice can retry it, and open a defect with the note id.

## Rotate MFA_ENCRYPTION_KEY

`MFA_ENCRYPTION_KEY` takes a comma-separated list. The first key encrypts; every listed key can
decrypt. Each secret is re-encrypted with the first key after the person's next good code, so the key
rotates without an outage.

1. Generate a key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. Store `<new key>,<old key>` as a new version of `bodha/staging/mfa-encryption-key` and redeploy `api`.
3. Wait until everyone with two-step has signed in once (the access log shows sign-ins); anyone who has
   not can have two-step reset by their admin, or by support for HQ people, people in several practices
   and organization admins ([Clear two-step for one person](#clear-two-step-for-one-person)).
4. Store `<new key>` alone and redeploy. If the old key may have been exposed, skip the wait: store the
   new key alone at once and have two-step reset for everyone, by admins and by support as in step 3.

## Clear two-step for one person

First ask the person to sign in, choose **Use a recovery code** and then **Set up a new phone**. A practice's admin
can reset someone who works only there. Only when neither works, and only after identifying the person by a call to
a number already on file, run from the API task:

`python -m app.scripts.clear_two_step <email> <practice or hq> "<how identified, ticket>"`

`practice` and `hq` name the kind of account, because one email can have both. It turns two-step off, stops their
recovery codes and ends their sessions; they set two-step up again at the next sign-in when their role needs it. It
is recorded as Bodha support in the access log of their practices and in HQ activity. Keep patient details out of
the reason.

## Rotate CLEARINGHOUSE_ENCRYPTION_KEY

`CLEARINGHOUSE_ENCRYPTION_KEY` also takes a comma-separated list, the first key encrypting and every key
decrypting. A clearinghouse password or key is sealed again only when an admin saves the connection
with it, so the old key stays listed until every SFTP connection has been saved again.

1. Generate a key as above and store `<new key>,<old key>` as a new version of
   `bodha/staging/clearinghouse-encryption-key`; redeploy `api` and `worker`.
2. Ask each practice that sends over SFTP to enter its password or key again in Settings, Setup,
   Clearinghouse and save (the access log shows `saved clearinghouse connection`).
3. Store `<new key>` alone and redeploy both. If the old key may have been exposed, store the new key
   alone at once: sending and response polling stop for each SFTP practice (503 `the saved clearinghouse
   password or key cannot be read on this server; save it again`) until an admin saves it again, and the
   practice should change that password or key at its clearinghouse.

## Clearinghouse responses not arriving

The worker polls each SFTP connection's response folder every ten minutes and logs only counts and
error codes: `clearinghouse responses fetched` (`practice`, `files`), `clearinghouse poll failed`
(`practice`, `reason`, the error code such as `unavailable` or `invalid`, or the exception class when
the poll failed unexpectedly), `clearinghouse file unreadable` (`practice`, `reason`, the exception
class) and `clearinghouse file too large` (`practice`, `files`, `limit_mb`). Each poll also writes its
outcome on the connection, and Setup → Clearinghouse shows it to the practice as **Responses checked**
with the time and, after a problem, what it was.

```
filter message like /clearinghouse/
| fields @timestamp, message, practice, files, reason
```

A repeated failure is almost always on the practice's side: a changed password, a rotated host key (the
admin reads and confirms the new one in Setup), a removed folder, or an address allowlist at the
clearinghouse that lacks the NAT gateways' addresses. Test connection in Setup shows the same message
the poll meets. Files that are not 999 or 277CA acknowledgments (reports, 835s) are stored and kept as
`other` or `unreadable` and never fetched again. A file larger than `MAX_UPLOAD_MB` (40 by default) is
never fetched and holds nothing up; `clearinghouse file too large` repeats every poll until the
clearinghouse ages it out. 999 and 277CA files are far smaller, so it is almost always a report or an 835.
A poll reads at most 100 MB and a session lasts at most two minutes; a larger backlog continues at the next
poll. File storage not answering is not counted; a file whose reading otherwise fails three times is set aside (the connection shows `1 response file could
not be read`): the biller can download it from the clearinghouse and add it with **Upload response**.
Saving the connection again with the same host, port and response folder keeps the cut-off of the first
connection to them; a new response folder starts its own cut-off a day before the save, so a response
that arrived there earlier has to be uploaded by hand.

## Stored files without records

The worker's daily orphan sweep writes one `orphan file sweep` line to the worker log with counts only:
`deleted`, `kept`, `recent` (younger than 24 hours), `intake` (left in the inbox folders), `unknown`
(a key of a shape the sweep does not know, left alone) and `unknown_folders` (a practice folder with
no practice row, left alone). It deletes only objects whose owner row does not exist (a note, a
remittance or an evaluation run), such as an upload whose database transaction failed, or what a purge
failed to remove.

```
filter message = "orphan file sweep"
| fields @timestamp, deleted, kept, recent, intake, unknown, unknown_folders
| sort @timestamp desc
```

`unknown` or `unknown_folders` above zero means objects nothing in Bodha accounts for: list them with
`aws s3 ls --recursive s3://<bucket>/practices/<practice id>/` (keys hold ids only) and find their source.
Do not delete them by hand while they may belong to a record; Object Lock keeps every version for seven
years in any case.

## Scanned pages without highlights

The worker reads the pages without text of each read note with Textract every 30 seconds, newest notes
first, once per PDF ([0096](decisions/0096-highlights-on-scanned-pdfs.md)); notes read before migration 0039
are caught up by the same job, so there is nothing to run. A scan shows "This PDF is a scan, so highlights
show in Text view" until its pages are read.

1. Look for `scanned pages wait for page reading` warnings in the worker log. The code in brackets says why:
   `AccessDeniedException` means the task role lacks `textract:DetectDocumentText` (apply
   `infra/tofu/modules/app`); throttling or service errors pass on their own. Nothing is written while it
   waits, so every note is read once Textract answers. `reading the scanned pages of note … failed (…)` names
   one note and the error type; the job goes on with older notes and lets that note rest 10 minutes, then 20,
   and after a third failure writes a `refused` run for it ([0149](decisions/0149-model-fixes-after-the-december-audit.md)). The count is kept in the worker's memory, so a
   worker restart gives every note three new tries.
2. See what was read for a note (one row per PDF, never changed):

   ```
   select created_at, file_sha256, outcome, engine, pages_read, pages_skipped
   from ocr_runs where note_id = '<note id>' order by created_at;
   ```

   `not_needed`: every page has its own text. `refused`: the PDF could not be opened, or Textract refused
   every page sent. `pages_skipped` counts pages past the cap of 20, over 10 MB, or refused; the PDF view names
   them under its toolbar ("Scanned pages 21–48 not read for highlights", [0114](decisions/0114-note-size-assignment-and-cost-alert.md)).
3. Cost: $1.50 per 1,000 pages read (first million a month). Every read of a note first reads its scanned
   pages, up to 120, four at a time for at most two minutes ([0149](decisions/0149-model-fixes-after-the-december-audit.md)); `page reading stopped before the read`
   means Textract was unavailable or slow then, and Gemini transcribed the pages left. This job then reads up
   to 20 pages per PDF again for the highlights. `select
   date_trunc('day', created_at), sum(pages_read) from ocr_runs group by 1 order by 1 desc;` gives the pages
   read per day. To stop reading, set `OCR_BACKEND=fake` only outside production; in production remove the
   role's permission instead, and the job waits.

## A note failed as "Too long to read"

Before a note is sent to the model, the worker counts its PDF's pages and estimates its input; a note over
`GEMINI_PDF_PAGES` (1,000 pages) or `GEMINI_INPUT_TOKENS` (1,048,576) fails at once with the count and the limit,
and Gemini's own refusal of an over-long input or an answer cut at its output limit fail the same way
([0114](decisions/0114-note-size-assignment-and-cost-alert.md)). Nothing is retried and nothing is spent.

1. The reason is on the note ("This note could not be read. Too long to read: 1,240 pages, limit 1,000") and in
   `select revision, status, error from analyses where note_id = '<note id>' order by revision;`.
2. It is almost always a whole chart uploaded as one visit note. Ask the practice to upload the visit's own pages
   and void the long note. Raise the settings only when the model in `GEMINI_MODEL` takes more; the defaults are
   Gemini's documented limits.

## "Visit code missing" on a note whose text states the code

A note billed without a visit code takes the one its text states when it is read: a code after a label such as
"CPT coded", "CPT", "E/M", "Billing" or "Level of service", a code alone under such a label, or one alone at the
end of the note ([0121](decisions/0121-billed-code-from-the-note-and-documentation-measures.md)). The note detail's
`note.billed_source` is then `note` and the billed code history shows a revision with reason `note`.

1. It stays `none` when the text names two different visit codes, when a person has edited the billed codes, or
   when the code sits next to an address, ZIP, MRN, ID, account, room, phone or fax label.
2. Notes read before 14 December 2026 are filled on their next read only. Ask the coder to type the code in
   Billed codes, which compares at once; changing the visit type also reads the note again.

## Costly notes

HQ's Spend page lists the notes whose readings together cost more than 20 cents (`COSTLY_NOTE_CENTS`), and the
`costly-note` alarm emails the alerts topic when a reading takes a note past the line
([0114](decisions/0114-note-size-assignment-and-cost-alert.md)). It is an alert only: nothing is held.

1. Find the alerts: `filter logger = "bodha.costly_notes" | fields @timestamp, practice_id, analysis_id,
   cost_microusd` in the worker and reader log groups.
2. See why the note cost that much: `select revision, reason, status, input_tokens, output_tokens, cost_microusd
   from analyses where note_id = (select note_id from analyses where id = '<analysis id>') order by revision;`.
   Many readings point at a note read again and again (payer changes, replaced PDFs); one reading with a very
   large input points at a very long note.
3. The alarm is created by `infra/tofu/modules/watch`; apply it once after this release.

## Copied-text index: backfill and rebuild

Notes are indexed for copied text when they are read ([0083](decisions/0083-copied-text-across-notes.md)).
The worker indexes read notes that have no index yet every 5 minutes, in batches of 200 for up to 2 minutes
while each batch comes back full, so notes read before
migration 0032 need no manual step.
After a change of `SECRET_KEY` (the fingerprints are keyed from it) every note is indexed again by a one-off
task with the API image, which can also cover a single practice or a wider range. Without options it covers every practice and the
dates of service of the last 180 days:

```
python -m app.scripts.backfill_passages
python -m app.scripts.backfill_passages --practice <practice id> --days 60 --batch 200
```

It prints `N notes read, M indexed` per page and is safe to run again; a note already indexed for its
current text is left as it is. Patterns it finds keep the time their note was read, so they do not show
as new in the morning email. The worker removes passages more than 180 days after the date of service,
and those of voided notes, once a day (`passage prune` in the worker log on failure).

## Email intake: a message did not arrive

Work from the outside in. Never open a stored message to find out: the records say what happened.

1. DNS: `nslookup -type=mx intake.bodhaai.co` must answer `10 inbound-smtp.us-east-1.amazonaws.com`.
2. SES: `aws ses describe-active-receipt-rule-set --region us-east-1` must name `bodha-staging-intake`
   with its rule enabled. If another rule set is active, someone activated it; do not switch it back
   without the owner.
3. Storage: `aws s3 ls s3://<inbound bucket>/ses-inbound/` (the bucket in `EMAIL_INTAKE_BUCKET`, `bodha-staging-mail-inbound-<account>`) lists messages not yet handled; unread objects expire after 14 days. A message without its
   `.json` envelope means the function did not run or failed: read its log group (and the function's
   errors metric). An envelope that stays more than a few minutes means the worker failed on it: search
   the worker log for `email intake message <message id> failed`. Each failure is also an
   `email intake failed` activity entry with no practice, giving the error's type; the worker tries the
   message again 10 minutes later, 6 times at most, and the sixth entry says Bodha left it unread:

   ```
   select detail, created_at from activity where action = 'email intake failed'
   and changes @> '[{"field": "message", "after": "<message id>"}]' order by created_at;
   ```

   To have a message that was left unread taken in once the cause is fixed, within 14 days of its arrival,
   give it a new message id; the activity log is append-only, so a new id is what starts the count again.
   Copy the message first, then the envelope with its `message_id` changed to the new id:
   `aws s3 cp s3://<inbound bucket>/ses-inbound/<message id> s3://<inbound bucket>/ses-inbound/<message id>-r1`,
   `aws s3 cp s3://<inbound bucket>/ses-inbound/<message id>.json envelope.json`, set `message_id` in
   `envelope.json` to `<message id>-r1`, `aws s3 cp envelope.json s3://<inbound bucket>/ses-inbound/<message id>-r1.json`,
   then delete `envelope.json` and the two old objects. The copy kept under `ses-retained/<message id>` stays;
   the new id gets its own.
   `AMAZON_SES_SETUP_NOTIFICATION` is the test object SES writes when the rule is created and stays.
4. Worker: `EMAIL_INTAKE_DOMAIN` must be set on the worker task, or it skips email intake, and `EMAIL_INTAKE_BUCKET` must name the inbound bucket, or it looks in the documents bucket.
5. Records: the message's row in Received (or, for an address no practice holds, in SQL) gives the
   outcome and reason:

   ```
   select message_key, practice_id, outcome, reason, accepted_files, refused_files, created_at
   from intake_messages where created_at > now() - interval '1 day' order by created_at desc;
   ```

   `not_authenticated` means the sender's domain did not pass DMARC (or has no DMARC record);
   `sender_not_allowed` that the practice has not allowed that address or domain; `files_refused` that no
   PDF could be placed from page 1 (the file reasons say why).

A practice whose address may have leaked chooses New address; mail to the old one is then refused and
recorded. Raw messages stay under `ses-retained/` for seven years like every stored document.

## Google, Microsoft or Yahoo sign-in: "no verified email"

The sign-in page says "This Microsoft account has no verified email." (or Yahoo, or Google) when the service's ID
token does not vouch for the address ([0140](decisions/0140-security-audit-fixes.md)).

- Microsoft, a work or school account: the app registration must emit the optional ID token claims `email` and
  `xms_edov` (Entra admin center, App registrations, the Bodha app, Token configuration, Add optional claim, ID;
  [DEPLOY.md](DEPLOY.md#self-sign-up-and-sign-in-services)). When both are set, the person's directory has not
  verified the email's domain; they sign in with a password instead. Personal Microsoft accounts are trusted
  without `xms_edov`.
- Yahoo: the app needs the OpenID Connect permission `email`. With it, Yahoo has not verified the address; the
  person verifies it with Yahoo or signs in with a password.
- Google: the person verifies the address with Google or signs in with a password.

## Refresh the free email domain list

Domain claims, domain joins, single sign-on routing and email intake treat a domain as a public email service
when it, or a domain it belongs to, is on `PUBLIC_EMAIL_DOMAINS` or on the vendored list
`backend/app/services/data/free_email_domains.txt` (free and disposable services from
[microlinkhq/free-email-domains](https://github.com/microlinkhq/free-email-domains), MIT,
[0140](decisions/0140-security-audit-fixes.md)). To refresh it, download `domains.json` and `LICENSE.md` of one
commit into a new empty folder and, from the repository root, run

```
backend/.venv/Scripts/python.exe tools/vendor_free_email_domains.py <folder>/domains.json <folder>/LICENSE.md --commit <sha> --retrieved-on <YYYY-MM-DD>
```

It refuses an entry that is not a lower-case domain, and rewrites the list, its licence and
`free_email_domains.meta.json`. A practice whose own domain is listed cannot claim it; ask upstream to add the
domain to its allowlist, then refresh.

## Single sign-on: set up and recover

Bodha support never configures a customer's single sign-on and never signs in for them
([0061](decisions/0061-saml-single-sign-on.md)). The customer's practice admin (Settings → Security) or
organization admin (the organization's Single sign-on tab) does it; support guides them.

Set up with the customer:

1. The domain must be verified first (Team → Email domains, or the organization's Domains tab). Single
   sign-on can only cover verified domains of the same practice or organization.
2. The admin chooses Set up single sign-on, then gives their IT admin the Entity ID and Reply URL (ACS),
   or the downloaded metadata. NameID format: email address. The identity provider must sign the
   assertion or the response with SHA-256 or stronger, must not encrypt the assertion, and must offer
   the HTTP-Redirect binding for sign-in requests. If it sends the email in an attribute instead of the
   NameID, the admin enters that attribute's name; for the person's name, the name attribute.
3. The admin uploads the identity provider's metadata file or enters its https metadata URL, chooses the
   domains, saves, and runs Test sign-in. Test sign-in signs no one in: it shows whether the response was
   accepted, the email's domain, whether the account exists and whether two-step came from the identity
   provider, or the reason it was refused.
4. To skip Bodha's two-step for people the identity provider already verified, the admin enters the
   `AuthnContextClassRef` their provider sends after multi-factor sign-in (Entra ID:
   `http://schemas.microsoft.com/claims/multipleauthn`; Okta and Google Workspace send their own value
   only when configured; Test sign-in shows what arrived).
5. Only then Require single sign-on, with at least one break-glass admin who has a password and two-step.

Certificate rollover: upload the new metadata while the old certificate is still in use. Bodha keeps the
current certificates beside the new ones, so both verify; remove the old one after the identity provider
switched. Certificates show their expiry; one past it no longer verifies.

A broken identity provider (expired certificate, deleted application, wrong entity ID):

1. Look at the refusals without opening anything: in SQL,
   `select created_at, detail from auth_events where kind = 'sign_in_failed' and detail like 'single sign-on:%' order by created_at desc limit 20;`
   The reason says what failed (`signature`, `audience`, `issuer`, `recipient`, `expired`, `request`,
   `replayed`, `domain`). The practice's access log shows `single sign-on refused` with the same reason.
2. A break-glass admin signs in with email, password and two-step, and either uploads corrected metadata
   or turns Require single sign-on off. Everyone else can then use passwords or Google, Microsoft or Yahoo
   again until it is fixed (people who never had a password use Forgot password).
3. Only if no break-glass admin can sign in (they left, or lost two-step and recovery codes), and only on
   a written request from the customer's contract contact confirmed by phone on file: run, from the API
   task, `python -m app.scripts.lift_sso_requirement <connection id> "<who asked, ticket>"`. The connection
   id is the last path part of the customer's Entity ID. It appends a version with Require single sign-on
   off, written as Bodha support in the access log and in HQ activity, and changes nothing else; the
   customer's admin then fixes the configuration.

## Google Drive: set up the Picker

The Google Drive button on Upload notes and a bulk audit's Notes panel needs five values; while any is missing
`GET /api/config/picker` answers `{ "picker": null }` and the button is not drawn ([0123](decisions/0123-google-drive-and-project-rules.md),
[0132](decisions/0132-lasting-drive-connection-and-folders.md)). Each person connects Google Drive once per practice;
the API keeps Google's refresh token sealed in `drive_connections` and hands the browser one-hour tokens, and the
browser downloads the picked files itself.

| Setting | Holds | Where |
|---|---|---|
| `GOOGLE_CLIENT_ID` | the OAuth client Continue with Google already uses | tfvars `google_client_id` (unchanged) |
| `GOOGLE_PICKER_API_KEY` | a browser API key restricted to the Picker API | Secrets Manager `bodha/staging/google-picker-api-key`, a plain string, created by hand; tofu reads it and hands it to the api task |
| `GOOGLE_PICKER_APP_ID` | the Cloud project number, digits only | tfvars `google_picker_app_id`; empty leaves Drive off |
| `GOOGLE_CLIENT_SECRET` | the sign-in client's secret; the API exchanges each connection's code with it | Secrets Manager `bodha/staging/google-client-secret`, put by hand (already read by the api task once `google_client_id` is set) |
| `DRIVE_TOKEN_ENCRYPTION_KEY` | Fernet keys, comma-separated for rotation, that seal each refresh token | the secret `bodha/staging/drive-token-encryption-key`, generated by apply, for the api task; see below |
| `GOOGLE_DRIVE_REDIRECT_URI` | optional; the `redirect_uri` of the code exchange. Empty means the scheme and host of `APP_URL` (`https://www.bodhaai.co`), Google's documented value for a popup; set `postmessage` only if the first connection fails with `redirect_uri_mismatch` | tfvars `google_drive_redirect_uri`, put in the api task's environment when not empty |

In the Google Cloud console, in the project that owns the sign-in OAuth client:

1. APIs & Services → Library: enable **Google Picker API** and **Google Drive API**.
2. APIs & Services → Credentials → Create credentials → API key. Edit it: Application restrictions **Websites**
   with `https://www.bodhaai.co/*` and `https://docs.google.com/*` (the Picker runs in a frame on docs.google.com
   and says "API developer key is invalid" without it); API restrictions **Restrict key** to **Google Picker API**
   only. Save, and copy the key.
3. Credentials → the OAuth 2.0 client of Continue with Google → **Authorized JavaScript origins**: add
   `https://www.bodhaai.co` (scheme and host only). Keep its redirect URIs as they are; the popup's code is
   exchanged with the origin as its redirect address, which Google accepts for an authorized JavaScript origin.
4. Google Auth Platform → Data access (the OAuth consent screen's scopes) → Add or remove scopes: add
   `https://www.googleapis.com/auth/drive.file` (non-sensitive) and save.
5. Cloud overview → Dashboard → Project info: the **Project number** (digits, not the project ID) is the app ID.

Then, with `--profile bodha`:

```
aws secretsmanager create-secret --name bodha/staging/google-picker-api-key --secret-string file://picker-key.txt
```

(`put-secret-value --secret-id bodha/staging/google-picker-api-key` to change it later; delete `picker-key.txt`
afterwards). Set `google_picker_app_id = "<project number>"` in `production.auto.tfvars` and apply: the plan
fails if the secret does not exist yet, so create it first. The api task gains `GOOGLE_PICKER_APP_ID` and
`GOOGLE_PICKER_API_KEY` in a new task definition: re-run `deploy.yml` for the current SHA to put it in effect. To
turn Drive off, set `google_picker_app_id = ""`, apply and re-run the deploy.

The refresh-token key `bodha/staging/drive-token-encryption-key` is generated by apply like the EHR key, and the
api task gets it as `DRIVE_TOKEN_ENCRYPTION_KEY` whenever `google_picker_app_id` is set. Rotate it as the EHR key: the new key first, the old one after it, redeploy the
api; each token is sealed again under the new key when it is next used, and the old key can be dropped once no row
was used under it for a while. Losing it means everyone connects Google Drive again.

**How long a connection lasts.** While the Google app's publishing status (Google Auth Platform → Audience) is
**Testing**, Google ends every refresh token after 7 days and people must connect again; once it is **In
production**, a token lasts until the person revokes it, disconnects, or leaves it unused for 6 months. Publishing
the app is the owner's step. When Google ends a token, the next pick says "Connect Google Drive again." and the row
in `drive_connections` reads `revoked_reason = 'refused'`.

Check on the first pick from `https://www.bodhaai.co/upload`: Connect Google Drive opens Google's window once and
the screen then reads "Connected as …"; the Picker lists PDF and Word files and lets folders be picked; a picked
folder lists its files ("Listing … files…"); and the browser console shows no Content Security Policy refusal. A
connection refused with `redirect_uri_mismatch` reads "Google refused the Drive redirect address" in the API's 422
answer: set `google_drive_redirect_uri = "postmessage"` in `production.auto.tfvars` and apply. Apply registers a new
api task definition with `GOOGLE_DRIVE_REDIRECT_URI`; the next release runs it, or re-run `deploy.yml` for the
current SHA to run it at once (never point the service at OpenTofu's newest revision: its image is the `image_tag`
placeholder). A failure
reaches the error reports named `GoogleDrive <type> [status]` (for example `GoogleDrive DriveRequestError 403`), with
no file name or token.

## Restore from backup

Decide first what was lost: a mistaken change in the database, deleted documents, or the whole
instance. Record the incident and start the breach assessment if PHI may have been exposed.

Database to a point in time:

1. RDS console, the instance, "Restore to point in time", a time just before the damage, as a new
   instance with the same parameter group, subnet group, security group and KMS key.
2. Stop the reader's scaling and scale `worker` and `reader` to zero (DEPLOY, Releases that stop reading) and put
   the app in maintenance (a fixed-response rule on the load balancer's
   listener CloudFront reaches: port 443 while `edge_https = true`, port 80 before) so nothing writes to the old
   instance.
3. Update `bodha/staging/database-url` and `bodha/staging/runtime-database-url` to the new endpoint (the
   restored instance keeps both roles), run the `migrate` task (it should be a
   no-op), then redeploy `api`, `worker` and `reader` (the worker back to one task, the reader's scaling resumed) and remove
   the maintenance rule.
4. Check readiness, then rename the instances so the restored one carries the production name;
   keep the old one stopped until the incident is closed, then delete it.

A partial repair (one practice's rows) is done by restoring to a separate instance and copying
only the affected rows back, reviewed by two people.

Documents: the bucket is versioned and under Object Lock, so a deleted or overwritten PDF is
recovered by deleting its delete marker or copying the earlier version back, for seven years:

```
aws s3api list-object-versions --bucket <bucket> --prefix practices/<practice id>/notes/<note id>/
aws s3api delete-object --bucket <bucket> --key <key> --version-id <delete marker version id>
```

## Close and purge a practice

Records are kept at least seven years from creation and seven years after a practice closes
([0038](decisions/0038-seven-year-retention-and-tamper-evidence.md)). A practice that leaves is closed,
not deleted; its records are purged only once that period has passed.

1. Export what the practice is owed first (approved codes, and the access log from Insights, Access log,
   which is itself logged) and record the handover.
2. In HQ, end or block the practice, cancel any live subscription, then Close it and type its name. Every
   user is signed out, open provider requests are cancelled, queued reads stop, and HQ activity records
   `practice closed`. Nothing is deleted; HQ shows the date after which it may be purged
   (`closed_at` + `RETENTION_DAYS`, at least 2557 days).
3. After that date, and only if no legal hold, audit or investigation needs the records, Purge it in HQ
   and type its name. Bodha writes the practice's access log, with its chain columns, to
   `archives/practices/<practice id>/access-log.csv`, deletes the kept copy under `ses-retained/` of every
   email the practice received that no other practice's intake record names, deletes the practice's rows
   (the practice row stays as `purged`, HQ activity stays), records `practice purged` with the rows
   removed, the kept emails removed and the archive's entry count and SHA-256, and deletes the objects
   under `practices/<practice id>/`. If deleting the kept emails fails, the purge stops before any row is
   deleted; Purge again. Postgres refuses the purge before 2557 days whatever the request says.
4. If the worker log shows "stored files of purged practice … were not removed", the next orphan sweep
   deletes them once they are 24 hours old.
5. Object versions stay until their seven-year Object Lock retention and the lifecycle rule end them;
   monthly backups taken while the practice was open age out seven years after each was taken. Tell the
   practice the date by which every copy is gone, and record it.

## Verify the audit log

The access log (one chain per practice) and HQ activity (one chain) are hash-chained by Postgres.

1. In HQ, Activity, choose Verify audit log (`POST /api/hq/audit-log/verify`). Each run is itself recorded
   as `audit log verified` with its result, which leaves a dated checkpoint in the activity chain.
2. Every chain intact: nothing to do. Keep the head sequence and hash if an auditor asks for a checkpoint
   outside Bodha.
3. A broken chain names the practice (or HQ activity), the first entry number and the problem:
   `missing rows` (an entry was removed), `broken link` (an entry's link does not match the one before) or
   `changed row` (an entry's content no longer matches its hash). Treat it as a security incident: do not
   change anything, record the result, compare with the latest backup taken before the reported entry
   (restore it to a separate instance and run `select * from bodha_verify_audit_log()` there), and review
   CloudTrail and the database logs for who connected as the schema owner. The runtime role cannot change
   or delete these rows, so a break means the schema owner, a superuser or a restore did.

## Change protected rows

Append-only tables, written-once columns, closed practices and every retained row are guarded by
triggers. A correction that truly needs one (for example a migration's data fix) is done only by the
schema owner, reviewed by two people and recorded in the incident or change record:

```
begin;
set local bodha.maintenance = 'on';
update ...;
commit;
```

The setting is ignored for any role that does not own the tables, so `bodha_runtime` cannot use it. A
change to `access_log` or `activity` breaks their hash chain at that entry, which the next verification
reports; record why beforehand.

## Migration 0038 stops on doubled visit-level answers

0038 adds one-answer-per-request for visit-level requests
([0102](decisions/0102-engineering-leftovers-of-6-december.md)). If a request already holds two provider
answers, the migrate task fails with "N visit-level requests carry more than one provider answer" and the
release stops before the new services start; nothing is changed or removed. List them in a
`bodha_runtime` session ([Where to look](#where-to-look)):

```
select request_id, count(*), min(created_at), max(created_at)
from provider_attestations where purpose = 'level_change'
group by request_id having count(*) > 1;
```

Both answers are signed records and stay. Put the request ids in the change record and have
engineering add a migration that leaves those requests out of the index's predicate, then release
again.

## Migration 0042: requests Bodha sent

0042 lets a provider request carry no sender when Bodha sent it after another request: the gap
questions that follow a provider's "Add an addendum" ([0103](decisions/0103-small-items-of-6-december.md)).
It rewrites no row. Requests Bodha sent before it still name the person who sent the visit-level
request; in the access log they are the `asked provider` rows by Bodha (`bodha-levels`) whose detail
ends "after the provider chose an addendum". Its downgrade stops with "Bodha has sent provider requests
that no person sent" once one exists, and changes nothing.

## Migrations 0046 and 0047: bulk audit

0046 creates the audit tables, adds the nullable `notes.project_id` and its foreign key `NOT VALID`, in one
transaction with a 30-second lock timeout: it takes the notes table for a moment and scans nothing. A failure rolls it
back whole, so the release is simply run again. 0047 then, each step on its own outside a transaction, validates the
key (reads `notes` without blocking writes), builds `ix_notes_project`, `ix_notes_regular_work` and
`uq_notes_scope_file` `CONCURRENTLY`, and drops `uq_notes_practice_file` `CONCURRENTLY`; before that it installs
`bodha_refuse_audit_note` and its triggers on `addendum_requests`, `approved_claims` and `claim_export_items`
([0113](decisions/0113-bulk-audit.md)). If 0047 stops part way (a lock timeout, a cancelled task), run the release
again: every step is `IF NOT EXISTS`, `IF EXISTS` or `OR REPLACE`, and an index a failed build left invalid is dropped
and built again before anything relies on it. Until 0047 finishes, the old practice-wide file index still holds, so
nothing is ever unguarded. Its downgrade stops with "bulk audit projects exist" once a project exists.

A read of a note dated before 1 Jan 2023 fails at once with "Visit levels before 1 Jan 2023 follow the older E/M
rules" ([0117](decisions/0117-engine-fixes-after-review.md)), and one no vendored ICD-10-CM release covers with "No
code set for dates of service before ...", before any model call and never retried; uploads, the preview, the
watched folder, email intake and the EHR pull refuse such dates before storing a note (the watched folder moves the
file to `rejected/` with the reason, an EHR document is recorded as `no_code_set`). The code-set date is not written
anywhere: `icd.served_from()` takes it from the first release in `icd.RELEASES`.

## Vendor an older code set

A release is a key in `icd.RELEASES`: `2024` serves fiscal year 2024 from 1 Oct 2023, and `2023-04` is a mid-year
update serving from 1 Apr 2023 to the end of the fiscal year, after which the `2023` release stops. Each key needs both
files, the codes and the conventions, or the first claim check that needs them fails. From the repository root, with
the zips downloaded to a folder of their own (`--sources`; leave it out to download):

```
python tools/vendor_icd.py --release 2023 --serves-through 2023-03-31 --url <order file zip> --page <page> --sources <folder>
python tools/vendor_icd_conventions.py --release 2023 --url <tabular and index zip> --guidelines <guidelines pdf> --sources <folder>
```

Pass `--serves-through` only for an October release a mid-year update ends early. Compare the October and April order
files first: vendor the update as its own release only if it adds codes or changes a billable flag
([0113](decisions/0113-bulk-audit.md), amended 2026-12-13). A fee schedule year is a value in `fees.CALENDAR_YEARS`;
for a year whose conversion factor changed mid-year, vendor the latest quarterly release and name the earlier one:

```
python tools/vendor_pfs_rvu.py --year 2024 --release RVU24D --title "<title>" --url <zip> --factor-from 2024-03-09 --earlier-release RVU24A --earlier-title "<title>" --earlier-url <zip>
```

The tool refuses if the earlier release prices any of its payable codes otherwise. Then check memory with
`python tools/catalog_memory.py` (backend virtual environment, from the repository root): it prints the resident
memory after each release. On 2026-12-13 each ICD-10-CM release cost about 34 MB, each fee schedule 10 to 12 MB and
everything Bodha loads (six ICD-10-CM releases with their conventions, five fee schedules, the NCCI tables and the HCC
model) 330 MB, about 360 MB resident, against 2 GB for the worker and reader and 1 GB for the API, which loads the ICD
catalog at start and the rest on first use.

## Refresh the CMS code sets

`codes/data/cms_codes.tsv.gz` holds every HCPCS Level II code with its CMS add and termination dates, and the codes of
the clinical laboratory fee schedule and the ASP drug pricing file ([0141](decisions/0141-code-sets-and-claim-lines.md)). Refresh
it each quarter from the latest posted files: the alpha-numeric HCPCS file (HCPCS quarterly update page), the CLFS file
(its download passes the AMA license page, as the fee schedule files do) and the ASP payment limit file. cms.gov refuses
some clients; `curl -4` has worked. Download each zip into its own new empty folder, then from the repository root:

```
python -I tools/vendor_cms_codes.py --hcpcs <zip url> <page> --clfs <zip url> <page> --asp <zip url> <page> --retrieved-on <YYYY-MM-DD> --sources <hcpcs folder> <clfs folder> <asp folder>
```

The tool reads each zip from those folders (leave `--sources` out to download), keeps code numbers and dates and
nothing else, and writes the artefact with its manifest. Until the next refresh, a code CMS adds in a later quarter is
not confirmed, and a coder keeps it with a reason.

## Migration 0048: audit verdicts

0048 creates `audit_verdicts` (append-only, with the trigger `bodha_verdict_scope` that refuses a verdict for a note
outside its project), adds its purge step, adds `review_rounds.project_id` with its key `NOT VALID`, and widens the
checks on `notes.status` (`audited`) and `ehr_documents.reason` (`no_code_set`) `NOT VALID`, in one transaction under
a 30-second lock timeout that scans nothing ([0116](decisions/0116-project-notes-through-review.md)). Then, each step
on its own outside a transaction, it validates the key and both checks (reads without blocking writes), builds
`uq_review_rounds_open_scope` `CONCURRENTLY` and drops `uq_review_rounds_open_group` `CONCURRENTLY`. If it stops part
way, run the release again: the transactional part is skipped once `audit_verdicts` exists, an invalid index is
dropped and built again, and until the new index is built the old one still allows one open round per group. Its
downgrade stops while a verdict, an audited note, a project round or a `no_code_set` refusal exists.

Audited notes are never billed: `audited` is not a status any billing, export or claim query takes, and the database
trigger of 0047 still refuses a claim, an export line or a request for a project note. To see a project's verdicts:
`SELECT reason, count(*) FROM audit_verdicts WHERE project_id = :id GROUP BY reason`.

## Migration 0049: Critical audit risk headlines

A note compliance holds for a critical audit risk is now headed "Critical audit risk", as its score and risk list
say ([0119](decisions/0119-screenshot-review-fixes.md)). 0049 renames the stored headline of the notes placed before
it, inside the release's migration transaction under a 30-second lock timeout (`SET LOCAL`):

```
UPDATE notes SET headline = 'Critical audit risk' WHERE lane_reason = 'audit_risk' AND headline = 'High audit risk'
```

It changes no other column and no other headline; no trigger guards `notes` against an update, and it writes nothing
to the access log or activity. It reads the whole notes table but locks only the rows it renames, so it is quick; if
the lock timeout stops it, the transaction rolls back and the release is simply run again (a run after a success
finds nothing left to rename). The migrate task runs before the new services start, and the old API and worker
keep placing notes until they are replaced, so a note placed in that window can still read "High audit risk". Once
the release has finished, count them:

```
SELECT count(*) FROM notes WHERE lane_reason = 'audit_risk' AND headline = 'High audit risk'
```

A note placed again takes the new headline. Running 0049's `UPDATE` again, as the schema owner and noted in the
change record, renames the rest at once. Its downgrade renames every `audit_risk` headline "Critical audit risk" back to
"High audit risk", including those of notes placed after 0049.

## Migration 0050: batch names

0050 creates `upload_runs`, the review queue's batches ([0122](decisions/0122-review-queue-batches.md)), in one
transaction under a 30-second lock timeout: the table with its unique index on a system run's channel and practice
day, one run written for every upload run already in `batches` (`DISTINCT ON (upload_run)`, so its time is its
first batch's, read from `batches` and `notes` once), then the triggers `bodha_stamp`, `bodha_no_delete`,
`bodha_write_once` (every column but `name`) and `bodha_no_truncate`, `SELECT, INSERT` and `UPDATE (name)` for the
runtime role, and its purge step before the bulk audit projects'. It adds nothing to `batches` and locks no table
the app writes beyond the share lock of the read. Its downgrade stops while a batch has a stored name. Intake notes
taken before 0050 stay under Earlier notes.

To see a practice's batches: `SELECT id, channel, day, name, created_at FROM upload_runs WHERE practice_id = :id
ORDER BY created_at DESC`. To see which batch a note is in: `SELECT b.upload_run FROM notes n JOIN batches b ON
b.id = n.batch_id WHERE n.id = :note`.

## Migration 0051: project rules

0051 creates `audit_rule_drafts` (append only), `audit_project_rules` (never deleted; the kind, the coder's sentence,
the draft and who made it written once) and `audit_rule_hits`, with triggers that refuse a row whose project is not of
its practice and a hit whose note or rule is not of its project, grants the runtime role `SELECT, INSERT` on the first
two, `UPDATE` on a rule's settings, status and who and when, and `SELECT, INSERT, DELETE` on the hits, and adds the
three to the practice purge before the notes ([0123](decisions/0123-google-drive-and-project-rules.md)). It runs in one
transaction under a 30-second lock timeout and scans nothing, so a failure rolls it back whole and the release is run
again. It follows 0050. Its downgrade stops with "project rules or their drafts exist" once a draft or rule exists.

Drafting rules needs the API task to reach the model: with `GEMINI_BACKEND=developer` it reads `GEMINI_API_KEY`, which
every task already has; on the demo backend Turn into rules answers "Bodha could not turn this into rules just now".
A draft's model call is one attempt cut at `TEXT_MODEL_TIMEOUT_SECONDS` (40 s) with a thinking budget of
`TEXT_MODEL_THINKING_BUDGET` (1024); a timeout answers the same "try again" with nothing kept. A ledger row whose
`answer` has `repeat_of` is a second send of the same words that reached the model while the first was answered; its
cost is real and it proposed nothing. Approving, editing or removing a rule judges the project's notes again in a
fixed handful of queries under the project's rules lock (`pg_advisory_xact_lock` on `project-rules:<id>`); a read of
one of the project's notes waits for it, and the reverse.
To see a project's rules and their hits: `SELECT r.kind, r.status, count(h.id) FROM audit_project_rules r LEFT JOIN
audit_rule_hits h ON h.rule_id = r.id WHERE r.project_id = :id GROUP BY r.id`; draft costs:
`SELECT sum(cost_microusd) FROM audit_rule_drafts WHERE practice_id = :id`.

## Migration 0052: practice rules

0052 creates `audit_practice_rules` (never deleted; the kind, the sentence, the draft and who made it written once)
and `audit_rule_jobs`, lets `audit_rule_drafts.project_id` be null for a practice's drafts, and gives
`audit_project_rules` `practice_rule_id` (unique per project), `excluded_by`, `excluded_at` and the status `excluded`
([0130](decisions/0130-practice-rules.md)). Triggers refuse a practice rule whose draft is not a practice draft of
its practice, a copy whose practice rule is of another practice or draft, and a job whose project is not of its
practice; `practice_rule_id` is written once. The runtime role gets `SELECT, INSERT` and `UPDATE` of the settings,
status and who and when on practice rules, `UPDATE` of `excluded_by` and `excluded_at` on project rules, and
`SELECT, INSERT, DELETE` on jobs. The practice purge deletes jobs and practice rules after the copies and before the
drafts. It runs in one transaction under a 30-second lock timeout and follows 0051. Its downgrade stops with
"practice rules, their drafts, copies or jobs exist" once any of them exists.

A practice rule change writes one `audit_rule_jobs` row per open project it changed; the worker's shared job
`project rule re-checks` judges those projects again and deletes the rows. A row older than a few minutes means the
job is failing for that project (the worker logs "re-checking the rules of project … failed"):
`SELECT project_id, count(*), min(created_at) FROM audit_rule_jobs GROUP BY project_id`. A practice's draft costs:
`SELECT sum(cost_microusd) FROM audit_rule_drafts WHERE practice_id = :id AND project_id IS NULL`.

## Migration 0056: rules as questions

0056 rewrites project rules of the retired kinds (`ros_minimal`, `exam_systems_below`, `exam_vitals_only`) as `custom`
questions, and a combined rule made only of those and at most one `billed_code_in` as one question scoped to that
rule's codes ([0131](decisions/0131-system-wise-checks-and-note-rules.md)). A combination whose joined question would
pass the 300 characters an edit allows is not joined: it stays combined, and each of its retired parts becomes a
question of its own ([0143](decisions/0143-migration-lock-and-foreign-key-indexes.md)). It removes the proposed
parts folded into a converted combination that no other live combination names, and, in open projects, deletes the
hits of every rule it changed and of the combinations whose parts changed kind. A closed project keeps its hits: its
rules are converted the same way, but nothing there can be checked again, so what it flagged stays flagged. It reads
every rule once with its project's status (a few rows per project), runs in one transaction under a 30-second lock
timeout with `bodha.maintenance` on, because `kind` is written once, and sets it off again. It follows 0055. Its
downgrade stops with "rules written as questions exist; 0056 is not downgraded" once a custom rule exists.

The converted questions have no answers until their notes are read again, so they show Not checked on each note and
count as not checked on the project, except a note a closed project's kept hit flags, which shows Flagged and is not
counted as not checked. A closed project offers no paid check. To see what it changed: `SELECT id, kind, params, status FROM audit_project_rules
WHERE kind = 'custom'`. Judging a project's rules again reads its notes 500 at a time and never calls the model.

## Migration 0057: file reads

0057 creates `file_reads`, one row per Gemini call that read an uploaded file's provider, date, place, patient,
payer and billed codes ([0135](decisions/0135-gemini-reads-upload-fields.md)): the practice, the file's SHA-256, the
SHA-256 of the request, the prompt version, the model, tokens, cost and price snapshot, and the answer (null when the
call failed after spending). It holds no file name and no page text. It adds the triggers `bodha_append_only`,
`bodha_stamp` and `bodha_no_truncate`, `SELECT, INSERT` for the runtime role, three indexes (practice and request,
practice, file and time, and time) and a purge step before the notes'. It runs in one transaction under a 30-second
lock timeout, scans nothing and follows 0056. Its downgrade stops with "files have been read into file_reads; 0057 is
not downgraded" once a row exists.

A call is cut at `FILE_READ_TIMEOUT_SECONDS` (20 s) or at the end of its request's 45 seconds, whichever comes first,
at most `FILE_READ_CONCURRENCY` (8) at once in one request or poll; a row with a null answer is a failed call whose
tokens were still paid. A call cut off by a timeout or the deadline leaves no row: what it spent is not known, and
the worker log says "a file's fields were not read within N s; what the call spent is not known". A file whose read
failed in any other unexpected way is logged as "a file's fields were not read (<exception type>)", with nothing
of the file. To see a practice's reads and their cost: `SELECT count(*), count(answer), sum(cost_microusd) FROM
file_reads WHERE practice_id = :id AND created_at >= :since`. The spend screen shows the same figure as "more
reading N uploaded files".

The request digest includes the model name, so the first preview of each file after this release, or after a change
of `FILE_READ_MODEL`, reads it again and costs about $0.002 a file.

The watched folder reads 25 new files at a time within 180 seconds a poll. A file the model could not read now
stays in the inbox under its own name and is read again at the next poll; while Gemini is down every poll asks
for at most one batch. Email intake keeps a mail whose files could not be read now in `ses-inbound/` for up to 6
tries 10 minutes apart; each try is an `email intake read later` activity entry naming the message and address.
After the last try the file is refused as "Bodha could not read the file; send it again later". To see mails
waiting: `SELECT practice_id, changes, created_at FROM activity WHERE action = 'email intake read later' AND
created_at > now() - interval '2 hours'`.

## Migration 0058: suggestion kind index

0058 builds `ix_suggestions_analysis_kind` on `suggestions (analysis_id, kind) INCLUDE (code_before, code_after,
action)` `CONCURRENTLY`, outside a transaction, so writes go on while it builds; it follows 0057. The bulk audit
lists read a note's visit finding and its added modifiers from this index alone instead of the wide `suggestions`
rows ([0133](decisions/0133-ten-thousand-notes-and-idle-cost.md#bulk-audit-lists-at-10000-notes)). It changes no
row and no grant. If it stops part way (a cancelled task), run the release again: an index a failed build left invalid
is dropped and built again, and a valid one is kept. Its downgrade drops the index `CONCURRENTLY`. To check it:
`SELECT indisvalid, pg_size_pretty(pg_relation_size(indexrelid)) FROM pg_index WHERE indexrelid =
'ix_suggestions_analysis_kind'::regclass`.

## Migration 0059: spend only grows

0059 takes `input_tokens`, `output_tokens`, `cost_microusd` and `price_snapshot` out of the `bodha_write_once`
trigger on `analyses` (`CREATE OR REPLACE TRIGGER`, the other columns, `model` among them, stay written once) and
guards them with a new trigger, `bodha_spend_only_grows`: once set, the counts and the cost never go down or back to
null, and the price snapshot keeps every model and price it holds and may only gain models. A read that failed after
the model was paid records that spend on its analysis; before 0059 the attempt that then succeeded could not add to
it, and the read failed for good with "Something went wrong while reading this note (...)" while the worker logged
"analysis … failed unexpectedly" with "bodha: analyses.input_tokens is written once". It runs in one transaction
under a 30-second lock timeout, changes no row and no grant, and follows 0058. Its downgrade puts the four columns
back under `bodha_write_once` and drops the new trigger and its function.

Reads that failed this way before the release stay failed; Read again on the failed notes
(`review_actions.retry_failed`) reads them once more. To find them: `SELECT id, note_id, finished_at FROM analyses
WHERE status = 'failed' AND input_tokens IS NOT NULL AND error LIKE 'Something went wrong while reading this note%'`.

## Migration 0061: foreign key indexes

0061 builds an index for each of the 151 foreign keys that no primary key, unique constraint or other index starts
with, `ix_<table>_<columns>` on 75 tables ([0143](decisions/0143-migration-lock-and-foreign-key-indexes.md)), each
`CONCURRENTLY` outside a transaction, so reads and writes go on while it builds; it follows 0059. Deleting a row
that other tables refer to, or changing its key, then finds the rows that refer to it through an index instead of
reading each of those tables whole. It changes no row and no grant. How long it takes, and how the release waits
for it: [DEPLOY, Releases that build indexes](DEPLOY.md#releases-that-build-indexes). If it stops part way (a
cancelled task), run the release again: the indexes already built are kept, and one a failed build left invalid is
dropped and built again. Its downgrade drops them `CONCURRENTLY`. While it runs: `SELECT relid::regclass, phase,
blocks_done, blocks_total FROM pg_stat_progress_create_index`. Once it has run, none is invalid: `SELECT
indexrelid::regclass FROM pg_index WHERE NOT indisvalid` lists nothing.

## Migration 0062: clearinghouse polls

0062 adds `polled_at`, `poll_error` (up to 300 characters) and `read_failures` (JSON, `{}` by default) to
`clearinghouse_connections`, outside the written-once guard
([0142](decisions/0142-claims-responses-remittances-and-stripe-order.md)). Each poll records its outcome there, and
Setup shows it as Responses checked; a response file that fails to read is tried three times and then set aside. It
runs in one transaction under a 30-second lock timeout, rewrites no row, changes no grant and follows 0061. Its
downgrade drops the three columns.

## Migration 0064: invitations per practice

0064 adds `user_tokens.practice_id`, the practice a set-password link was sent from, with its foreign key and
index, and `practice_memberships.invited_name` (up to 120 characters), the name the inviter typed
([0140](decisions/0140-security-audit-fixes.md)). It binds each unused invite link of a person invited by exactly
one practice to that practice; a person invited by several practices accepts each invitation on the Account page.
It runs in one transaction under a 30-second lock timeout, updates only those links, changes no grant and follows
0062. Its downgrade drops the index, the key and both columns.

## Migration 0069: organization period and provider names

0069 adds `practices.organization_pays_until` and the provider name parts `providers.last_name` (60 characters),
`first_name` (35) and `name_suffix` (10) ([0150](decisions/0150-leaving-combined-billing-and-engine-guards.md)). It
drops a leading title and trailing credentials (with or without commas and periods), takes a trailing Jr, Sr, II,
III or IV as the suffix and drops one middle initial, then fills the last and first name only where two plain words
are left; any other provider's claims show the provider name as missing until an admin sets both parts under
More, which the provider dialog opens by itself for such a provider. It runs in one transaction under a 30-second
lock timeout, changes no grant and follows 0064. Its downgrade drops the four columns.

A practice that left combined billing before this release has no `organization_pays_until`, so the rest of the
period it kept is not billed to its organization unless HQ sets that day. Such a practice still belongs to an
organization whose subscription is live, is not combined, renews today or later and has no live subscription of
its own.

## Migrations 0072 and 0073: message destinations and session tokens

0072 adds `provider_messages.sent_to` and `retired_at`
([0157](decisions/0157-provider-contact-changes-and-who-sees-what.md)); 0073 adds `sessions.previous_hash`, with an
index, and `rotated_at` ([0156](decisions/0156-sign-in-that-does-not-strand-people.md)). All four are nullable, nothing
is filled in and no grant changes, so the release before them keeps working. Sessions begun before the release go on;
the token a session held before its first renewal on the new release is the first one the 60 seconds apply to. Each
downgrade drops its columns.

## Migration 0083: sessions record two-step

0083 adds `sessions.two_step_passed` ([0179](decisions/0179-what-a-session-proves-and-reaches.md)): nullable, not filled in, no
grant changes, under a 30-second lock timeout, so the release before it keeps working. Sessions begun before the
release go on. Its downgrade drops the column.

## Load the synthetic gold set and report its accuracy

The gold set (`tools/gold_set/`, [0049](decisions/0049-synthetic-gold-set.md)) goes into one practice
used only for evaluation. Every upload is read by the live model, so loading costs 48 reviews, and each
evaluation run two reads per case.

Before the first load:

1. In HQ, create the evaluation practice. Its plan must allow 48 notes and 5 providers.
2. Invite an admin to it, set the password, sign in once in the browser, set up two-step verification
   and keep the authenticator secret shown during setup. Adopt a signature (approvals need one).
3. Turn off both provider level steps (accepting a lower level, approving a higher one) in the
   practice's review settings, so approvals send nothing to the synthetic providers.
4. Note the practice id (`GET /api/auth/me` as that admin).

Run from the repository root with the backend virtual environment:

```
backend\.venv\Scripts\python.exe tools\gold_set\load_gold_set.py --dry-run
set BODHA_EVAL_EMAIL=<admin email>
set BODHA_EVAL_PASSWORD=<admin password>
set BODHA_EVAL_TOTP_SECRET=<authenticator secret>
set BODHA_EVAL_PRACTICE_ID=<practice id>
backend\.venv\Scripts\python.exe tools\gold_set\load_gold_set.py
```

`--base-url` defaults to https://www.bodhaai.co; `--cases GS-01,GS-02` loads a subset. The loader refuses
any practice other than the one named, creates the synthetic providers if missing, uploads each note,
waits up to 30 minutes per note (`--timeout-minutes`) for Bodha's review, records the expected claim with
the override reason "coding guideline", approves it and marks it as an evaluation case. It prints one line
per case and a summary, never a secret. Re-run it until every case is loaded or already loaded: it skips
finished cases, picks up notes still being read, and refuses to mark a note approved with any other claim
(reopen or void that note in the app, then run again). A case where Bodha could not confirm a billed code
needs a person in the app.

Then, as the admin, choose Run evaluation in Insights, Quality, Evaluation (or `POST
/api/quality/evaluations`). When the run has finished:

```
backend\.venv\Scripts\python.exe tools\gold_set\report_gold_set.py
```

It writes `tools/gold_set/out/reports/evaluation-<run id>.md` (`--output` to choose the file, `--run-id`
for an older run) with the methods, agreement by element with 95% intervals (procedure lines, add-on codes,
units and place of service included, as n/a for runs from before they were scored), results by group and
every disagreement, the claim line ones in their own table. The numbers are provisional until a certified coder has reviewed the expected answers.
`tools\gold_set\render_notes.py` writes the PDFs to `tools/gold_set/out/pdf/` for a look without loading.

### Measuring how files are split

`tools\split_set\split_set.py` joins the gold set's notes into 90 files whose cuts are known (`--rounds 5` for 450) and
writes `tools/split_set/out/split-set.zip`. `read_in_task.py` reads them inside a one-off worker task, with the
deployed prompt and model, and stores nothing in any practice: put the zip in the bucket, run the task with
`python -c "<read_in_task.py>" <zip key> <answers key>`, fetch the answers, then delete both keys. Score them with:

```powershell
backend\.venv\Scripts\python.exe tools\split_set\split_set.py --answers <answers.json>
```

The figure that matters most is notes mixing two patients, then wrong with no warning. Run it after any change to the
boundary prompt, the field prompt or the model.
