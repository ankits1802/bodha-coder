# 0085 Release notes reach the HQ team once per release

Date: 2026-12-05

Context: the owner asked that every HQ member hear what a release brings once it is live. Sending mail from a
laptop needs AWS credentials and the worker's SES permission; nobody should have to remember a one-off task
after each deploy.

## Choice

- A release's notes are a plain text file in `backend/app/release_notes/` named for the release
  (`2026-12-05.txt`): the first line is the subject, the rest the body, in the layout every Bodha email uses
  (a line ending in a link becomes a button; lines after `--` are the footer). Notes carry no patient detail.
- The worker reads the files at start and every hour (`services.release_notes.send_release_notes`). For each
  release not yet recorded it takes a transaction advisory lock named for the release, emails every active HQ
  user (`users.role = 'hq'`, status `active`) and records `release notes sent` with "release: sent of total".
  A release with that record is never sent again, so two workers or a restart send nothing twice. If no email
  could be sent, nothing is recorded and the next hour tries again; a person whose email failed while others
  succeeded is logged and not retried.
- Practice people never receive release notes.

## Consequences

- Shipping a release with a new notes file is what sends it: the notes go out within minutes of the worker
  starting on the new image.
- The HQ Activity page shows when each release's notes went out and to how many people.

Amended by [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) (2026-12-17): each mail is recorded as it
goes (`release notes mailed`, one per person), a person whose send failed is tried again the next hour, and
`release notes sent` is written once every active HQ member has the notes, so a restart or a failed send no
longer mails anyone twice or leaves anyone out.
