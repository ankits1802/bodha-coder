# 0137 Email intake keeps each message once and stops trying a message that keeps failing

Date: 2026-12-17

## Context

[0046](0046-email-intake.md) has the worker copy each raw message to `ses-retained/<message id>` in the documents
bucket before it records or files anything, and leave a message that fails for the next poll. The copy was written
on every poll, before the message was checked against what was already kept. The documents bucket is versioned and
keeps every version for seven years under Object Lock (2557 days, governance mode), so each poll of the same message
added a version the app cannot remove: a mail whose files were read again later
([0135](0135-gemini-reads-upload-fields.md): up to 6 tries 10 minutes apart, polled every minute) left about 50
copies, and a message that failed every time was tried, and copied, every minute until its inbound objects expired
after 14 days. The standard-library parse of the raw message also ran on the event loop the reading loops share.

## Decision

- **Kept once.** After the envelope check (the envelope must name the message its key names), the worker asks the
  documents store whether `ses-retained/<message id>` is there (`exists`, a HEAD request) and writes it only when it
  is not. Every message the worker takes in, refused or read later included, is still kept for seven years, now in
  one version. The poll runs under the `email intake` advisory lock, so no other worker writes the same key between
  the check and the write.
- **Parsed off the event loop.** `read_mail` runs through `asyncio.to_thread`.
- **Failures counted where read-later tries are counted.** A message whose handling raises is rolled back and gets
  an `email intake failed` activity entry with no practice, since the failure can come before any address is known
  (`email_intake_retries.record_failed_try`). The entry names the SES message id and the time of the try, and says
  only the error's type, never its words, which may quote the message. Before it opens a message, the poll counts
  those entries (`failed_tries`): it skips a message tried less than `READ_WAIT` (10 minutes) ago, and after
  `READ_TRIES` (6) failures it no longer opens it at all. The sixth entry says "Bodha left it unread". The message
  and its envelope stay in the inbound bucket, unread, until they expire after 14 days; the copy kept at the first
  try stays.

## Consequences

- A message that cannot be taken in costs 6 tries over 50 minutes and one kept copy, and the reason is in the
  activity log rather than only in the worker log.
- A failure that would have passed on the next poll now waits 10 minutes, and 6 such failures in a row (a long
  database or storage outage) leave the message unread. OPERATIONS, Email intake, says how to have it read again:
  the activity log is append-only, so the operator copies the two inbound objects under a new message id before
  they expire.

Code: `backend/app/services/email_intake.py`, `email_intake_retries.py`.
Tests: `backend/tests/api/test_email_intake_failures.py`.

Amended by [0154](0154-outside-connections-mail-and-trials.md) (2026-12-22): mail to an address no practice has is not kept, and mail is opened only once accepted.
