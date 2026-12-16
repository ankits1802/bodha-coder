# 0148 Release notes reach each HQ member once, storage errors are retried, no lock waits on a storage write, and the EHR pull shares its slot for one run at most

Date: 2026-12-17

Amends [0085](0085-release-notes-to-hq.md).

## Context

The 17 December audit of the AI pipeline and background jobs (findings 2, 9, 10 and 13) found four ways the worker
lost or repeated work:

- **Release notes** ([0085](0085-release-notes-to-hq.md)) were recorded as sent only after the last email of a
  release went out. A stop or an error partway through left no record, so the next start mailed everyone again.
  Once one email had gone, the release counted as sent and the people whose send had failed never got it. The 17
  December notes go out the first time the new worker starts, so this release needs them to reach every active HQ
  member exactly once.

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

## Consequences

- Every active HQ member gets each release once, across restarts, failed sends and errors partway; the HQ
  Activity page shows who got it and when.

Code: `backend/app/services/release_notes.py`.
Tests: `backend/tests/api/test_release_notes_delivery.py`.
