# 0168 The access log keeps which notes a list, a search or an export showed

Date: 2026-12-22

Amends [0038](0038-seven-year-retention-and-tamper-evidence.md) and
[0036](0036-review-audit-trail.md).

## Context

An entry named one note at most. Lists, searches and exports show many patients and their entries kept a count, so the
entries found for one patient held only the times their note was opened.

## Decision

- **`access_log.note_ids`** (migration 0077) holds the notes an entry showed or handed out: the queue, Today's next
  notes, search, billing, compliance lists, copied text, provider days, the inbox, remittances, bulk audit lists and
  reports, claim files and exports. `record_access(..., seen=)` takes them.
- **Filters.** The access log's patient, birth date and note filters find these entries too.
- **The chain covers them.** The ids join an entry's linked content only when it has some, so every earlier entry keeps
  its hash. The access log's CSV has them in a last column, `note_ids`.
- **Today.** `GET /api/today` names up to three notes and is logged when it does. The sidebar and the note review ask
  with `notes=false`, which returns counts, names nobody and is not logged.
- **An approval is stored before its provider is emailed.** The email no longer waits inside the transaction that holds
  the practice's access log. A failed email leaves the note approved and the request waiting for the daily message.

## Consequences

- Entries written before the release still hold a count only.
- A list of 200 notes adds about 7 KB to its entry before compression.
- Undoing migration 0077 after entries with ids exist breaks the check of those entries.
