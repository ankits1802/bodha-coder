# 0101 Uploads of thousands of notes go in small requests, and the queue shares the worker between practices

Date: 2026-12-06

Context: at the 5 December meeting the practice said it will start by uploading one provider's three years of
notes, then each week the notes of the providers finance lists as the highest utilizers: 1,000 to 5,000 PDF or
Word notes at once, mostly one provider, over hundreds of dates of service. Reading the upload path end to end
at that size found:

- **Page one failed for every file above 100.** The screen sent every file in one preview request and the
  server refuses more than 100, so 101 files or more all came back unread ("The files could not be read").
- **The upload was one request.** Starlette refuses a form with more than 1,000 files (a 400 that names no
  file). Below that, one request of hundreds of megabytes was read into the memory of the 1 GB API task, and its
  files were stored one by one in one transaction: well past the 60 seconds CloudFront waits for an answer,
  so the person saw a timeout while the server went on, and a retry then reported every file as already
  uploaded. There was no progress, no partial result and no resume. No limit bounded the body.
- **The table rendered every row**, each with two lists, a date picker, a code field and a visit type: for
  5,000 files hundreds of thousands of elements, re-rendered on every keystroke.
- **Long name lists**: the done screen listed every already uploaded file by name in one alert.
- **Today hid the backfill.** Being read chose batches whose date of service was in the last three days,
  while its empty state says "No uploads in the last 3 days": notes from 2023 never appeared, and a weekly list
  of recent visits could add a row for every provider and day.
- **One practice's backlog held up every other practice.** The worker took the oldest queued read across all
  practices, so 5,000 queued notes put every other practice's notes behind about five hours of reading.

Checked and fine at this size: 5,000 `File` objects in the browser (handles to the disk, read only when a
request is built); the model calls (8 at once per worker task, about 16 requests a minute, which the quota must
allow before workers are added; the adapter retries 408, 409, 425, 429 and 5xx with backoff and the worker tries a read again
after 30 seconds and 2 minutes); duplicate detection (by SHA-256, per file, within and across requests; the
provider row lock serialises two requests for the same provider), the per-note `next_revision` and object
writes, `uq_notes_practice_file`, the copied-text index (bounded by the 60-day window and a practice lock held
only after the model call), chart usage (one row per first read; 200 reported to the payment service every 5
minutes, 2,400 an hour, above the reading rate), the access log (one row per request), Recent uploads (50 a page
with a total), the queue's batch filter (one batch id, no list of batches), ALB (no body limit, 120 s idle) and
the Next.js proxy (`/api` is routed by the ALB to the API, and `src/proxy.ts` skips `/api`). Email intake takes
at most 50 attachments a message under SES's 40 MB, so it is not a path for thousands of notes.

## Choice

- **Limits on the server, one home.** `core.config.UPLOAD_REQUEST_FILES` (100) and `UPLOAD_REQUEST_MB` (100)
  bound `POST /api/uploads/preview` and `POST /api/uploads` through FastAPI's per-route `form_limits` and
  `max_body_size`: the 101st file is refused while the form is parsed (400 "Too many files. Maximum number of
  files is 100.") and a larger body before it is read (413). `MAX_UPLOAD_MB` (40 per file) must stay under
  `UPLOAD_REQUEST_MB`, so a single file always fits a request.
- **The screen sends small requests.** Page one is read 20 files or 20 MB at a time, two requests at once; a
  request refused for its content (422) is halved until the refused file stands alone, so one bad file leaves
  only itself unread. Rows fill in as each request answers, and the summary says how many files are still being
  read. The upload goes 25 files or 25 MB at a time, one request after another, each its own transaction (a
  file larger than that goes alone). A lost connection, 408, 429 or 5xx is tried again after 2 and 8 seconds.
- **One batch per provider, date and place, even across requests.** Files are grouped by date of service,
  provider and place, oldest date first, and a group that fits in one request is never split. A day larger than
  a request continues: each request names the batches of the one before in `continue_batches`, and a file whose
  provider, date, place and visit type match one of them joins it. The server accepts only batches this person
  opened by upload in this practice; any other id is 404 "batch not found" and nothing is stored.
- **Stopping and going on.** While sending, the screen shows "Sending notes" with "1,250 of 5,000 sent" and a
  progress bar, and the browser asks before the page is left. If a request is refused or still fails after the
  retries, what was sent stays sent: those rows leave the table, an alert says how many are being read, the bar
  shows the reason (for example "scan.pdf is larger than 40 MB"), and Start reading sends the rest. Done counts
  every request together. More than five already uploaded (or skipped) files are counted, not named. A request
  that was stored but whose answer was lost reports its files as already uploaded when tried again; nothing is
  stored or read twice.
- **The table shows 50 files a page** with the shared Pager ("1–50 of 5,000", Previous, Next) above it; Show
  opens the page holding the first file that holds back Start reading and focuses its field. Rows keep the
  table's semantics, labels and keyboard use; nothing is virtualised.
- **Today** lists the six batches uploaded most recently in the last three days (by upload time, whatever the
  date of service) and sums the rest in one row, "742 more uploads" with the share read and All uploads, which
  opens Upload notes and its Recent uploads (`TodaySummary.more_batches`).
- **The worker shares itself between practices.** `claim_next` first offers each practice's oldest due read,
  the practice with the fewest reads running first (`job_control.fair_candidates`), then falls back to the
  oldest due read. Within a practice the order stays first in, first out; since the screen sends the oldest
  dates first, a backfill is read oldest first, so each note's copied-text and repeat-visit checks see the
  earlier visits.

## Supported size and what to expect

| Step | Limit or rate |
|---|---|
| One upload on the screen | 5,000 notes, the size the practice named; no ceiling of its own. 100 files and 100 MB a request, 40 MB a file |
| Reading page one | 20 files a request, two at once; about 10 to 20 minutes for 5,000 notes of 300 KB on a 20 Mbit/s uplink, 2 to 4 minutes for 1,000 |
| Sending | 25 files a request, one at a time, each answered in seconds; about the same time again as page one, since the files are sent a second time |
| Reading by the model | one worker task reads 8 notes at once, about 30 seconds each: about 16 a minute, 960 an hour; 1,000 notes take about an hour, 5,000 about five and a quarter hours. Another practice with work takes about half of the reads meanwhile |

These figures are estimates from the code, the task sizes and the queue rate in DEPLOY.md, not a measurement.
`tools/load` can measure them on the compose stack with `NOTES_PER_UPLOAD=25`.

## Not done

- **Due dates of old notes.** A note is due the day after its date of service plus `TURNAROUND_HOURS`, so a
  three-year backfill is overdue on arrival and sorts first in the queue's default due order. Whether a backfill should be due from its upload instead is a product call left to the owner.
- **Page one in the browser.** Reading page one with the PDF.js already shipped would spare the API the CPU and
  the second transfer of every file; it needs a new preview contract and is left for a measured need.
- **Infrastructure.** Nothing here needs an infrastructure change. The API task has 0.25 vCPU and reads page
  one in Python, so a 5,000-file preview keeps it busy for several minutes; 0.5 vCPU for the API and, for a
  faster backfill, a second worker task or a higher `AI_WORKERS` (inside the Gemini quota) are the levers,
  applied by the owner through OpenTofu.

## Follows

- [0092](0092-upload-guesses.md) stands: its per-field guesses are applied as each page-one request answers.
- Today's Being read is chosen by upload time and shows at most six batches.

## Amended after review

An independent review of the change found six faults. Each is fixed as follows.

- **A retry split a day and called the person's own notes already uploaded.** When a request was stored but
  its answer lost (a CloudFront 504), the retry found every file held, opened no batch and answered
  `batch_ids: []`; the screen then sent the next request without `continue_batches`, so the rest of that
  provider-day opened a second batch, and Done listed the notes of the first try as already uploaded. Now the
  screen draws one **upload run** (a UUID) per upload and sends it with every request as `upload_run`; it
  replaces `continue_batches`. A batch opened by upload carries the run (`batches.upload_run`), and a file
  whose provider, date, place and visit type match a batch the same person opened by upload in the practice
  under the same run joins it. A file a note in one of those batches already holds is answered as accepted,
  with its batch, so a retry answers as the first try did and Done counts it as sent; a file held anywhere
  else stays a duplicate. The run is read after the provider rows are locked, so a retry that arrives while
  the first try still runs waits for it and sees what it stored. A run that is not a UUID is a 422.
  - Chosen over a per-request idempotency key with a stored answer: the answer can be rebuilt from what the
    run stored, so there is no second copy of file names (which can carry patient names) in a new table and
    no new table for the practice purge; and one run also covers a stop and **Start reading** again, where
    the requests are rebuilt from the rows left and would carry new keys. The server no longer takes batch
    ids from the screen, so the old `batch not found` guard has nothing left to guard.
  - What follows: a file a person keeps twice with the same bytes and sends in two requests of one run is
    counted as sent twice (one note is stored). A tab still sending across the release sends no run; its
    later requests open a batch each for a day split across requests, as before this decision, and nothing
    is stored twice.
- **Idle sign-out stopped an unattended upload.** Each answer while page one is read or notes are sent
  dispatches `WORKING_EVENT`, which the inactivity timer counts as use; the countdown starts again from the
  last answer. Page one shows patient names in the table, so this keeps a screen with names signed in for as
  long as reading runs (about a quarter of an hour for 5,000 notes); signing out mid-reading would throw the
  rows away, and the guard resumes as soon as reading ends.
- **Moving to another page kept sending with no screen.** The smallest sound fix: the leave guard lives as
  long as the Sending notes panel (the browser's prompt on close or reload, and "Stop sending notes and leave
  this page?" before a link to another page of the app), and the send stops before its next request when the
  upload screen goes away (back button, a menu that routes, a confirmed leave), so no send runs without a
  screen and files dropped again are matched against what was stored. Not chosen: a sender above the router
  with a global indicator, a larger change worth making only if people need to work elsewhere during a
  backfill.
- **Page one dropped why a file was refused.** A request of one file refused for its content (422) or size
  (413) leaves its row as **Left out** with the reason, out of the upload; the warn alert counts the rows
  still in the table whose page one failed, so it goes down as they are sent or removed.
- **Today and Recent uploads scanned every batch of a practice.** Migration 0041 replaces the index on
  `batches.practice_id` with one on `(practice_id, created_at)`, which also serves every lookup by practice,
  and adds a partial index on `upload_run`.
- **Smaller.** After a stop the panel counts on from the notes already sent (1,250 of 5,000, not 0 of
  3,750). The focus moves to the Sending notes heading when it replaces the table and to the bar's reason
  when a stop brings the table back. A 413 is Starlette's plain-text answer, which never reaches the app's
  error handlers, so the screen names the file itself: "scan.pdf is too large to upload".

Not changed: the focus when Done replaces the Sending notes panel.

## Amended 2026-12-06: the focus after an upload

When Done replaced the Sending notes panel the focused heading went with the panel and keyboard focus fell to
the page. Done now opens with **Upload complete** as a level-2 heading (`tabIndex` -1, out of the tab order)
that takes the focus through the feature's `useFocusWhen`, as Sending notes does, so a screen reader reads
where the person is before the alerts and actions below it. It names the end of the upload whether notes
were sent or every file was already uploaded. Not chosen: a `ref` on `Button` and `ButtonLink` to focus the
first action, which would skip the alerts that say what happened and changes two shared primitives for one
screen. `UploadDone.test.tsx` swaps the Sending notes panel for Done and checks the focus.

Amended by [0107](0107-batch-void-sample-presets-and-window-rows.md) (after review): `claim_next` takes the read
and its note together `FOR UPDATE SKIP LOCKED` and passes over a read whose note another transaction holds; a
database error while claiming is logged and the loop polls again instead of stopping the worker.

Amended by [0109](0109-same-visit-duplicates.md): the provider row lock still serialises two requests for one
provider, and a file stored by a request for another provider (or by intake) in the same moment is now answered
as already uploaded rather than failing the request: each note goes in with its batch in a savepoint before its PDF
is stored. A person's upload also leaves out a file whose provider, date of service and patient a note already
holds, naming it in `same_visits`, unless the file is marked Upload anyway.

Amended by [0111](0111-parallel-reading.md): reading by the model runs 32 notes at once across the worker and a
reader task, about 1,150 an hour (10,000 notes in about 9 hours); a model quota refusal no longer fails a note after
the retries, it waits and is read again. The second task and the higher `AI_WORKERS` named above are taken.

Amended by [0113](0113-bulk-audit.md): an upload may name an audit project (`project_id`): its files go under the project's provider, a file outside its billed codes is left out and named in `outside_codes`, and the notes stay out of the queue, Today's counts and the morning email.

Amended by [0114](0114-note-size-assignment-and-cost-alert.md): the screen asks `GET /api/uploads/limits` for
`MAX_UPLOAD_MB` and leaves a file over it out without sending it ("Too large: 52 MB, limit 40 MB"), so a single file
no longer reaches the 413; the server's refusal for every channel reads "scan.pdf is too large: 52 MB, limit 40 MB",
a protected or unreadable PDF is refused at page one, and Upload complete lists the files left out with their
reasons.

Amended by [0116](0116-project-notes-through-review.md): notes uploaded into a bulk audit project are reviewed in that project's queue (`/queue?project=`), never in the Review queue, and Read N again there reads only the project's failures.

## Amended 2026-12-16

The fields of each row are read by one Gemini call per file, at most `file_read_concurrency` at once a request, and kept by file digest ([0135](0135-gemini-reads-upload-fields.md)).

Amendment (2026-12-17): each upload request stores its notes in one transaction, but what its reads of the files cost is committed apart, right after the calls, so a request refused after its reads keeps that spend and the next request reuses the reads ([0135](0135-gemini-reads-upload-fields.md)).

Amended by [0155](0155-intake-waits-and-reads-stop.md) (2026-12-22): only practices on trial or active have their reads claimed.
