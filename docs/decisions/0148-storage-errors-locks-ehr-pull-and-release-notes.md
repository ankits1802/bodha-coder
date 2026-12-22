# 0148 Release notes and daily summaries reach each person once, storage errors are retried and no lock waits on storage, the EHR pull and the intake listing stay bounded, a purge deletes the emails it kept, and note links are not cached

Date: 2026-12-17

Amends [0015](0015-assignment-digests-and-provider-switch.md), [0085](0085-release-notes-to-hq.md) and [0111](0111-parallel-reading.md).

## Context

The 17 December audit of the AI pipeline and background jobs (findings 2, 9, 10 and 13) and its second pass on
security and jobs (findings 10, 11, 12, 14 and 17) found ways the worker lost or repeated work, held locks or slots
too long, or left patient documents behind:

- **Release notes** ([0085](0085-release-notes-to-hq.md)) were recorded as sent only after the last email of a
  release went out. A stop or an error partway through left no record, so the next start mailed everyone again.
  Once one email had gone, the release counted as sent and the people whose send had failed never got it. The 17
  December notes go out the first time the new worker starts, so this release needs them to reach every active HQ
  member exactly once.
- **Storage errors** failed reads for good. botocore's `ClientError` and `BotoCoreError` are not `OSError`s (only
  its two timeout errors are), so a document store that kept answering 503, throttled or could not be reached after
  botocore's 5 tries was logged as "failed unexpectedly" and the read failed permanently: before the model call at
  the document fetch, or after it at the write of the replies or the prompt record, which also lost a paid answer.
  `exists` already raised the core `Unavailable`, which no read retried either.
- **Storage writes under locks.** After the model answered, a read locked the analysis row, the project's
  `project-rules:<project>` lock (an audit note) and the note row, and only then wrote the replies and the prompt
  record to S3, with up to 5 botocore tries each, while every other read of the project waited on that lock. The
  same finding named two model calls made inside a transaction (the file-fields read of a note before the read and
  after it); an earlier change of this release fixed those (`file_reads.read_files` commits before it asks the
  model, noted on [0135](0135-gemini-reads-upload-fields.md) and tested by
  `test_a_note_read_holds_no_transaction_or_connection_while_its_fields_are_read`).
- **The EHR pull's slot.** A pass pulled every due practice one after another, each run allowed 10 minutes, in one
  of the two shared job slots ([0111](0111-parallel-reading.md)), so with several practices due the fifteen other
  shared jobs, the morning's daily rounds among them, ran in one slot for as long as the pass lasted. Practices were
  taken in the order they were created, so a long pass always served the same ones first, and a run an unexpected
  error stopped was never finished.
- **Daily summaries** ([0015](0015-assignment-digests-and-provider-switch.md)) had the release notes' fault: the
  `digest sent` record was written after the last digest of a practice went out, so a deploy that stopped the
  reminders job partway, or any error but a refused send, left no record and the next run mailed the practice's
  digest to everyone again.
- **The watched folder's history.** Every minute the intake poll listed every key under each practice's inbox,
  `processed/` and `rejected/` included, which hold every file intake ever kept or refused, and then dropped those
  keys. The listing grew with the practice's history, page after page of S3 requests each minute.
- **Emails kept after a purge.** Email intake keeps each raw message, attachments included, at
  `ses-retained/<message id>` in the documents bucket ([0046](0046-email-intake.md)), outside the practice's
  `practices/<practice>/` folder. A purge deleted that folder and the `intake_messages` rows, the only record
  of which practice a message came for, and left the messages: patient notes kept for good with nothing to find
  them by.
- **Note PDFs in the browser cache.** "Open PDF" (note review and the provider's request page) opens a signed S3
  link in a new tab. S3 sent no `Cache-Control`, so the browser could keep the PDF and show it again from its cache
  after the link expired and the person signed out, on a shared computer. Every PDF the API serves itself is
  already `no-store, private`.
- **Closing a project against a practice rule change.** The second pass found that a practice rule change wrote
  its access-log line, and so took the practice's access-log chain lock, before it shared each open project's row,
  while a close holds the row and takes the chain lock at commit: the two could deadlock. An earlier change of this
  release ([0130](0130-practice-rules.md)'s amendment) already writes that line after the copies, so this branch
  does not deadlock; what was missing was one stated order and a test that keeps it.

## Decision

### Release notes: one record per person, written as each mail goes

- **Per person.** Each mail that goes out is recorded at once, in its own commit, as a `release notes mailed`
  activity entry with no practice: the detail is the release, and `changes` holds the recipient's user id (field
  `recipient`), never the address. A run mails only the active HQ users of the release with no such entry, so a send
  that failed is tried again on the next hourly run, for that person alone.
- **Closed once everyone has it.** When every active HQ user has an entry, the release is recorded as
  `release notes sent` with "release: N of N", as before. A release with that record is never looked at again. A
  release sent before this change carries only that record and stays closed, and someone who joins HQ after a
  release reached everyone does not get its notes. Someone who joins while a send is still failing for another
  person gets them with that person.
- **One sender.** The job lock is `exclusive_job` on `release-notes:<release>`, held on its own connection, since
  the per-person commits would release a transaction lock taken on the job's session. Its key is the one the old
  code took, so an old and a new worker never send the same release at once.
- **A stop finishes the mail in flight.** Both email adapters send in a thread, which goes on after the task that
  waits for it is cancelled. Each send and its record therefore run as one shielded task, and a stop (the worker's
  `serve` cancels each job once) waits for it before the job ends, so a mail that went out is always recorded.
- **What remains.** A process killed outright (`SIGKILL`, a crash) between a send and its commit leaves one person
  without an entry, and that person is mailed again on the next start: a duplicate rather than a miss. A send whose
  answer is lost after SES took it does the same. A person whose address keeps failing is tried again every hour
  until the send goes or the person is made inactive.

### Storage errors are tried again like a model outage

- `S3ObjectStore.put`, `get` (the body read included) and `exists` raise one error, `StoreUnavailable` (an
  `Unavailable`, "the document store did not answer"), for every `BotoCoreError` and every `ClientError` except a
  missing (404) or refused (403) object, judged by the HTTP status. Those two keep botocore's error and still fail a
  read for good, since trying again cannot find or open the object. `exists` still answers False for a missing one.
- The worker tries a read or a rule check that meets any `Unavailable` again, as it does a model outage
  (`retry_delay`: 30 s, 2 min, 10 min within `AI_MAX_ATTEMPTS`), and records "A storage or network error stopped
  the read." A read that fails after the model answered keeps the spend of that answer, as every failed read does.

### A read writes its objects before it takes a lock

- Once the model has answered, `analysis_records.store_run` writes the replies (`analysis_response_key`) and the
  rendered prompt record (`analysis_prompt_key`) and answers their keys, the prompt's SHA-256 and the document key
  as plain values. Only then does the read lock the analysis, the project rules and the note, and
  `keep_run_inputs` sets those values on the analysis in that transaction, whether the read is kept or set aside.
  The prompt record names the document the read fetched, as the note was when it was read.
- **What remains.** A read whose claim was taken back meanwhile (a stale read recovered after 40 minutes) leaves its
  two objects at its own analysis revision's keys, and the next attempt of that analysis writes the same keys
  again. A write already sent when the read is cut off can still land, as before, since a thread cannot be
  stopped.
- **Not adopted: `idle_in_transaction_session_timeout`.** The audit suggested it as a backstop. A job lock
  (`core.db.exclusive_job`) holds its advisory lock in a transaction that stays idle for the whole job, by design,
  so a timeout short enough to help would end long jobs' locks; the database parameter group also belongs to the
  infrastructure, not to this change.

### The EHR pull shares its slot for one run at most

- A slot of its own was not possible: the worker's pool holds exactly the 7 connections `JOB_CONNECTIONS` counts
  ([0111](0111-parallel-reading.md) rejected 9), and a third shared slot or an own slot needs that pool, its
  defaults and the infrastructure raised together.
- Instead a pass takes the due practices longest waiting first (never pulled before any other, by the start of
  their last run, ties in the order created), always pulls the first, and starts no further practice once it has run
  `PASS_SECONDS` (2 minutes). It holds the slot for at most those 2 minutes plus one run, which keeps its 10 minutes,
  so a run stopped by time still says "Stopped after 10 minutes". The practices it left go first in the next pass,
  a minute later.
- A run an unexpected error stops is finished as `failed` with `server_error` ("EHR error" on the EHR panel), the
  reason the pull already gives a failure it cannot name, and the error is raised on so the pass logs it.

### One lock order for a bulk audit project

- Every path that locks a project takes its locks in this order: the practice's rules lock, the project row
  (`FOR UPDATE` to close it, `FOR SHARE` to change its rules, start or run its checks or upload into it), the
  project's rules lock, and the practice's access-log chain last, when its access-log line is written. A read takes
  only the project's rules lock. `test_project_lock_order.py` checks that a close and a practice rule's approval,
  rewording and removal lock the project before they write the access log.

### Daily summaries: one record per person too

- Each digest that goes out is recorded at once, in its own commit, as a `digest mailed` activity entry (detail
  the practice's local date, the recipient's user id in `changes`); a run skips the people recorded for the day,
  and a stop waits for the mail in flight and its entry. `digest sent` still closes the practice's day. A send the
  mail service refuses is logged and not tried again that day, as before.
- `services.mail_ledger` holds what release notes and digests share: `record_mailed`, `mailed_to` and
  `mail_before_stopping`.
- The per-practice `digest:<practice>` transaction lock is gone: the first per-person commit released it. The
  reminders job's `exclusive_job` lock already keeps one worker sending.
- An escalation of provider requests is marked in the commit of the digest that named it, before its entry.

### The intake poll lists only where files arrive

- `ListingStore.list_level(prefix)` lists one level, with `Delimiter="/"`: the files directly under the prefix and
  its folders. `intake_inbox.arrival_keys` lists the inbox that way, then lists each folder in it except
  `processed/` and `rejected/` in full. Provider folders hold only files that wait, so the poll's listing follows
  the work waiting, not the practice's history. Loose files at the inbox's top are still found and refused with
  the layout reason.

### A purge deletes the emails it kept for the practice

- Before `bodha_purge_practice` deletes the rows, `retention.purge_practice` deletes `ses-retained/<message id>`
  for every message an `intake_messages` row of the practice names, unless a row of another practice names it
  too; that practice's own purge deletes it later. A row with no practice (mail to an unknown address) keeps
  nothing. The purge records the count in `practice purged`.
- The delete runs inside the purge, after the access log archive is written and before the rows go, so a delete
  that fails stops the purge with every row still there, and HQ can purge again; deleting a key twice is
  harmless. Deleting after the commit, as the practice's own folder is, would lose the only record of which
  messages to delete when S3 failed.
- This keeps the retention rules of [0038](0038-seven-year-retention-and-tamper-evidence.md): a purge runs only
  2557 days after closing, and in the versioned, Object Lock bucket a delete adds a delete marker; each version
  stays until its lock ends and the lifecycle rule removes it, as for the practice's other files.

### Note links tell the browser to keep no copy

- `S3ObjectStore.signed_url` asks S3 to answer `Cache-Control: no-store, private` (`ResponseCacheControl`) beside
  `inline`. Both of its callers sign note documents.

## Consequences

- Every active HQ member gets each release once, across restarts, failed sends and errors partway; the HQ
  Activity page shows who got it and when.
- A few minutes of S3 trouble queue reads again instead of failing them, and a paid answer whose write failed is
  read again rather than lost; its first spend stays counted.
- The final save of a read in a large audit no longer holds the project's rules lock while S3 answers.
- However many practices pull from an EHR, the other shared jobs wait for the pull at most about 12 minutes, and
  every practice is pulled in turn.
- Each reader gets one daily summary a day, across deploys and errors partway; the HQ Activity page shows who got it.
- A practice's intake poll lists the files waiting in its inbox, however many files it kept or refused before.
- The browser keeps no copy of a note PDF opened from a signed link.
- A purged practice leaves no email it received behind, beyond the versions the bucket's lock and lifecycle keep.
- A bulk audit project's close and a practice rule change at the same moment wait for each other in one order.

Code: `backend/app/services/release_notes.py`, `backend/app/services/mail_ledger.py`,
`backend/app/services/digests.py`, `backend/app/adapters/object_store.py`, `backend/app/worker.py`,
`backend/app/services/job_control.py`, `backend/app/services/analysis.py`, `backend/app/services/analysis_records.py`,
`backend/app/services/ehr_pull.py`, `backend/app/adapters/object_listing.py`, `backend/app/services/intake_inbox.py`,
`backend/app/services/intake_arrivals.py`, `backend/app/services/retention.py`, `backend/app/services/intake_mail.py`.
Tests: `backend/tests/api/test_release_notes_delivery.py`, `backend/tests/adapters/test_object_store_errors.py`,
`backend/tests/api/test_storage_errors.py`, `backend/tests/api/test_reads_store_before_locking.py`,
`backend/tests/api/test_ehr_pass.py`, `backend/tests/adapters/test_object_store_links.py`,
`backend/tests/api/test_project_lock_order.py`, `backend/tests/api/test_intake_listing.py`,
`backend/tests/api/test_digest_delivery.py`, `backend/tests/adapters/test_object_listing.py`,
`backend/tests/api/test_purge_kept_mail.py`.

Amended by [0155](0155-intake-waits-and-reads-stop.md) (2026-12-22): a storage failure during intake is tried again, not recorded as a refusal.
