# 0142 Claim files, clearinghouse responses, remittances and Stripe events stay right under late events, races and bad files

Date: 2026-12-17

## Context

The 17 December engine audit and its second round found places where the claims and billing paths gave a
wrong answer:

- a payment failure Stripe delivered after the invoice was paid put a paying practice past due;
- a Medicare Advantage denial got the 180-day commercial appeal date instead of 60;
- two exports at once could put the same claim in two files, and a claim upload could undo a reopen or void;
- clearinghouse responses that arrived before a connection was saved again were never read;
- a file the clearinghouse had answered for could show "not delivered" and be offered again;
- claim checks counted bulk-audit copies of a chart as earlier visits;
- a $0 reversal read as "paid as billed";
- one response file too large to fetch stopped every file after it, and one bad file or connection stopped the
  rest of the poll;
- a 277CA rejection at the billing-provider level (HL 19), and a second claim under one patient level, were
  not read.

None of the billing webhook or clearinghouse paths can be exercised on production, so each rule below has a
test built from the specification: Stripe's event model, and X12 835, 999 and 277CA (005010X214) segments.

## Decision

**A payment failure counts only while its invoice is unpaid and still the latest.** Stripe does not deliver
events in order and retries a failed delivery for up to three days. For `invoice.payment_failed`, the Stripe
adapter fetches the invoice and the subscription when the webhook runs. The failure counts only while the
invoice is `open` and is the subscription's `latest_invoice`. Otherwise the event applies the subscription as
Stripe reports it, with no payment outcome. This amends [0028](0028-subscription-billing.md): "a failed payment
on an active subscription" is now a failure that still stands.

**Appeal windows by the plan type that applies.** The plan type comes, in this order, from:

1. CLP06, read with the same codes Bodha sends in SBR09 (16 Medicare Advantage, CI commercial, MA and MB
   Medicare, MC Medicaid);
2. the payor chosen on the matched note;
3. the practice's payer list.

A line none of these places stores `unknown` and takes the shortest of the practice's windows, never the
commercial one. This amends [0017](0017-remittance-intake-query-governance.md), which fell back to commercial.

**Reversals.** A line under CLP02 22 is Other, never paid as billed. A denied or downcoded line that a
reversal from the same payer undoes (same claim reference, code and date of service, billed and paid amounts
negated) has no appeal date, and its appeal letter is refused. The payer's claim control number (CLP07) is not
used, so no migration is needed. This amends [0017](0017-remittance-intake-query-governance.md).

**Claim checks stay in their scope.** The earlier visits a claim check counts come only from the same scope:
a bulk-audit copy is never an earlier visit of regular work, nor the reverse, as
[0113](0113-bulk-audit.md) keeps audits apart.

**Exports take each note once.**

- The claims CSV and the claim lines lock the notes they take with `FOR UPDATE SKIP LOCKED`, the same as
  sending a claim file. A second export at the same moment finds those notes taken and leaves them out.
- A named CSV export lists only the notes named.
- A note whose claim file is being sent, or was sent, is left out of both exports; naming one answers 409.
- `mark_exported` is one `UPDATE ... RETURNING` that marks only notes still approved and not exported. A reopen
  or void made while a claim file uploads stands.
- Reopening is refused while the note's claim is with the clearinghouse. It opens again once the claim comes
  back rejected.

**A response outranks a delivery outcome.** A 999 or 277CA linked to a file shows the clearinghouse has the
file, so its claims are never offered for resending, even when the upload reported a failure or wrote no
delivery row. This amends [0051](0051-clearinghouse-837p.md), where a failed delivery always left the claims
ready.

**277CA levels.**

- Each `TRN*2` under a patient level starts a new claim and takes only its own STC segments, as 005010X214
  allows 2200D to repeat.
- A billing-provider level (HL 19) rejected with no claims under it, at category A3, A4, A6, A7, A8, E0, E3 or
  E4 or with action code U, rejects every claim the file billed under that provider and the response does not
  list (RFI 1331 and 1332). The provider is found by its NM1*85 NPI (XX) or tax id (FI) in the stored 837P.
  When the stored file cannot be read, or the identifier is not in it, every claim of the file the response
  does not list is rejected, so none is left waiting.
- A claim listed under a rejected provider level is rejected too, with the provider's statuses before its own.

**The poll reads a bounded amount from each connection.**

- Each connection is polled in one SFTP session, with a deadline of 120 seconds that closes the session.
- A listing of more than 20,000 names is refused.
- Files are read in 32 KB parts with no read-ahead. The bytes actually read are counted, whatever size the
  listing gave, and a file is left out once it passes the upload limit (`max_upload_mb`).
- Files are read one at a time, each read, stored and released before the next, and a poll stops at 100 MB.
  The rest waits for the next poll.
- A file over the limit is never fetched and never holds up the files after it.

**One file or connection never stops the others.**

- Connections are polled least recently first. Any error ends only that connection's poll, and the next one
  runs.
- A 999 or 277CA whose control number cannot be one Bodha sends (1 to 9 digits) is kept unlinked.
- A file whose reading fails is tried three times, then set aside. Each try is counted before the read, so a
  crash counts too. A file is stored only after it has been read.
- Reading a response takes a lock per practice before it looks for an earlier copy, so the same file read
  twice at once is recorded once and then as a duplicate. Duplicates are recorded on purpose, so a unique index
  was not used.

**Responses that arrived before a save are read.** A save writes a new connection row. The poll skips files
older than the practice's earliest connection with the same host, port and response folder, less a day, so
saving again no longer moves that floor. A new folder starts its own floor; a biller can upload older files
by hand. This amends [0051](0051-clearinghouse-837p.md).

**Each poll's outcome is kept and shown.** `clearinghouse_connections` gains `polled_at`, `poll_error` (up to
300 characters) and `read_failures` (tries per file), migration 0062. These columns are outside the written-once
guard. Setup shows **Responses checked** with the time, and what stopped the last check.

## Considered

- Limiting SFTP to paid plans: a product call, not made here.
- Refusing a void while a claim file is sent: a note whose claim was delivered can already be voided, so the
  sending window is no different. The guarded `mark_exported` keeps the void.
- A unique index on `claim_export_items.note_id`: downloading an export again lists the same notes in a new
  export, so the index would refuse it.
- Comparing a Stripe event's `created` time with the last event applied: the invoice and subscription fetched
  when the webhook runs answer the same question from Stripe's current state.
- An "unknown" delivery outcome, or uploading under a temporary name and renaming: not needed once a response
  outranks the delivery outcome.

## Consequences

- A payment failure costs up to two more Stripe calls when it arrives.
- A practice a late failure put past due before this change stays past due until its next Stripe event.
- Response files beyond 100 MB in one poll, or beyond 50 files, wait for the next poll ten minutes later.
- Migration 0062 adds three columns with defaults; it rewrites no rows.
