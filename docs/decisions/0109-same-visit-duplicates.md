# 0109 The same visit twice is caught at upload and held after reading, and a file stored twice at once is already uploaded

Date: 2026-12-09

## Context

Bodha refused a second copy of a note only when the bytes were the same: each upload checked the file's SHA-256
against the practice's live notes (`held_digests`), and `uq_notes_practice_file` (unique practice and SHA-256 while
not voided, migration 0015) backed it. Two gaps were left.

- **The same visit in a different file.** A re-exported or re-scanned PDF of a visit has other bytes, so it was
  read, placed and could be approved and billed a second time. The provider day already flagged two visits of one
  patient on one date (`visit_same_day`, [0080](0080-coding-rule-fixes.md)), but only as a line to read in the
  note's Same day row; nothing held the claim.
- **Two uploads of one file at the same moment.** Both passed `held_digests` before either committed; the second
  insert broke `uq_notes_practice_file`, the API answered 500 and the request's other notes were rolled back with
  it. The provider row lock that every upload and intake takes ([0101](0101-large-uploads.md)) already serialises
  two requests for one provider, so the race was between requests that place the file under different providers,
  or a person's upload and an intake channel doing so.

## Choice

- **One visit, one rule, one matcher.** Two notes are the same visit when they have the same provider, the same
  date of service and the same patient: `remittance_matching.same_patient(name, birth_date, other_name,
  other_birth)` compares the names with `same_person` (letter tokens of two or more letters, so case,
  punctuation, extra spaces and "REYES, MARISOL" against "Marisol Reyes" do not matter; the smaller set, of at
  least two tokens, within the larger) and the birth dates when both are known. The provider day
  (`day_rules`) and stay history (`claim_checks`) each had a private copy of this; both now call the one function.
  Place of service is not part of the rule: an office visit on the day of a facility admission is a real second
  visit that the person confirms (below), and `admission_same_day` still flags it.
- **At upload (a person's upload only).** The preview reads the patient page one names (the "Patient:" label, else
  the file name's patient) and a labelled birth date (`upload_matching.seen_patient`, `birth_date_in`, four-digit
  years only), and returns `same_visits`: the live notes of that patient on the date of service page one gives,
  whatever their provider (`same_visits.same_day_notes`). The screen marks the row Same visit while its provider
  and date are one of those notes', names the note by its file name with a link to it, and leaves it out until
  the person presses Upload anyway. Returning every provider's note lets the screen follow a provider chosen or
  guessed after page one without asking the server again. `POST /api/uploads` checks again with what it stores
  (the plan's provider and date, page one's patient) and leaves out a match that the detail does not mark
  `upload_anyway`, naming it in `same_visits`; this also catches two files of one visit dropped together. The
  corrected-file case keeps its own path: Replace PDF on the earlier note, which the row's link opens.
- **Intake takes the file.** Email, the watched folder and the EHR pull have no one to ask, so they never leave a
  same visit out (`Uploader.source` decides); the reading holds it.
- **After reading, a hold for every channel.** A read note (a current analysis, not voided) is held while another
  read, live note of its practice has the same provider, date of service and patient and the pair has not been
  confirmed as separate visits (`same_visits.open_same_visits`). It is computed when asked, never stored, so voiding
  either note clears it at once. Placement uses the existing lane and headline: coder, reason `same_visit`,
  headline "Same visit as another note", after compliance and a waiting provider and before a return; never
  sampled. Approval refuses it on the server for every path: `approval._refuse_unready` (Approve, compliance
  Confirm and Keep, each note of a bulk approval and round approval) answers 409, `round_members.excluded_from_bulk`
  makes bulk approve and auto-approval pass over it, and round approval leaves it for review one by one. Note
  review lists it first in the Overview's Needs a decision card ([0104](0104-note-review-in-four-tabs.md)) as "Same
  visit as scan-0042.pdf", linked, with Separate visits for those who can approve or confirm the note.
- **Separate visits is a recorded decision.** `POST /api/notes/{id}/separate-visits` `{other_note_id, reason}`
  (admin, coder, compliance; not on a blind note) writes a `note_changes` row with field `separate_visit` on each
  note, the other note's id as the new value and the reason, by whom and when, append-only like every change;
  the access log gets `confirmed separate visits` with the other note's id. Confirming on either note clears the
  pair. A `note_changes` row was chosen over a new table: it already is the append-only record of in-place
  decisions on a note, is purged with the practice and shows in History. Rejected: a `decisions` row keyed
  `same_visit:<id>` (no new check constraint, but decisions are answers to Bodha's findings and would be counted
  in the agreement and override figures).
- **The order of reading cannot hide a pair.** The worker takes a transaction lock on practice, provider and day
  (`same_visits.lock_visit`) before it places a note it read, then places the `ready` notes of the same visit
  again (`placement.refresh_visit_partners`, `SKIP LOCKED`, as the repeat-visit refresh does), so two notes of one
  visit read at once never both see the other unread and both auto-approve. Voiding and restoring place the
  partners again as well.
- **A file stored twice at once is already uploaded.** Every channel inserts notes through `uploads._add_note`,
  which now inserts the note, and the batch when it is the first note of its plan, inside a savepoint
  (`held_files.unless_held`, the one shared helper); `uq_notes_practice_file` refusing it rolls back only that
  savepoint, and the file is answered under `duplicates` (the email outcome Already uploaded, the watched folder's
  rejected file, the EHR document's `duplicate` with the note that holds it). Any other integrity error is raised.
  The PDF is stored only after its row is in, so the losing insert leaves no object; and a batch opens only with a
  note it keeps, so a race never leaves an empty batch. Chosen over an advisory lock on practice and digest: the
  savepoint answers the database's own rule, whoever broke it (a restore racing an upload included), and takes no
  lock a second channel would need to know about.

## Follows

- **Migration 0044** (after 0043): widens `ck_notes_lane_reason_allowed` with `same_visit` and
  `ck_note_changes_field_allowed` with `separate_visit` (drop, add `NOT VALID`, validate, under a 30-second lock
  timeout). The downgrade moves `same_visit` notes to `code_changes` and refuses while a `separate_visit` row
  exists, since those rows never change.
- API: `FilePreview.same_visits` (`PreviewSameVisit`), `FileDetail.upload_anyway`, `UploadResult.same_visits`,
  `NoteDetail.same_visits` (`SameVisitNote`), `LaneReason` gains `same_visit`, `NoteChangeRecord.field` gains
  `separate_visit`, and `POST /api/notes/{id}/separate-visits` answering `NoteDetail`.
- Existing notes are not placed again by the migration: a pair already read shows its hold in note review and on
  approval at once, and takes its lane at the next placement of either note (a decision, a reading, a void).
- `first_page_text` moved from `upload_preview` to `note_files` so the upload can read page one without importing
  the preview; `held_digests` moved to `held_files`.
- Amends [0104](0104-note-review-in-four-tabs.md) (Needs a decision lists same visits first, and the Overview's tab
  counts them), [0080](0080-coding-rule-fixes.md) (`visit_same_day` stays a line to read; the hold is this record's),
  [0092](0092-upload-guesses.md) and [0101](0101-large-uploads.md) (the upload leaves out a same visit, and a batch
  opens only with a note it keeps).
- Not done: a same visit across providers (a scribe filing under the wrong provider) or across dates is not
  caught; the preview does not ask the server again when a row's date is changed to another day (the upload's own
  check covers it); Replace PDF still checks the new PDF's SHA-256 before it writes, without the savepoint.

## Files

`backend/app/services/same_visits.py`, `separate_visits.py`, `held_files.py`, `uploads.py`, `upload_preview.py`,
`upload_matching.py`, `note_files.py`, `remittance_matching.py`, `day_rules.py`, `claim_checks.py`, `routing.py`,
`placement.py`, `analysis.py`, `approval.py`, `round_members.py`, `round_approval.py`, `note_voids.py`,
`note_view.py`, `ehr_documents.py`, `email_intake_files.py`, `intake.py`; `backend/app/api/routes/notes.py`,
`routes/uploads.py`, `bodies.py`, `responses/notes.py`, `responses/uploads.py`; `backend/app/models/tables.py`,
`models/audit.py`; `backend/alembic/versions/0044_same_visit_decisions.py`. `frontend/src/features/upload`
(`uploadEntries.ts`, `uploadEdits.ts`, `uploadSending.ts`, `components/FileRow.tsx`, `FileStatusCell.tsx`,
`FileSummary.tsx`, `UploadDone.tsx`, `strings.ts`), `frontend/src/features/note-review` (`components/SameVisitItem.tsx`,
`DecisionNeeded.tsx`, `OverviewTab.tsx`, `HistoryChanges.tsx`, `ReviewPanel.tsx`, `reviewTabs.ts`, `tabProps.ts`,
`strings.ts`), `frontend/src/lib/api/notes.ts`, `types.ts`, `lib/labels.ts`, `components/shared/noteStatus.ts`.

## Tests

`backend/tests/services/test_same_visit_rules.py` (the matcher: case, punctuation, spacing, order and birth dates;
placement order and no sampling), `test_upload_matching.py` (birth date and the patient page one names),
`backend/tests/api/test_same_visit_uploads.py` (the preview's same visits with their provider; a birth date both
sides know; the upload leaving out and reporting a same visit and taking it with Upload anyway; email and EHR
intake taking it and the reading holding both; a file stored in the same moment answered as already uploaded with
the rest kept and no object or batch left, for the upload, intake and an EHR document),
`backend/tests/api/test_same_visit_reviews.py` (both notes held and refused 409; bulk approval passing over a note
whose lane was left behind; Separate visits on one note clearing both, recorded with who and why and refused
again; a reason and a pair required; voiding one freeing the other; a rescan of an approved visit held;
compliance Keep refused; a round leaving the note out), `backend/tests/migrations/test_0044_same_visit_decisions.py`;
`frontend/src/features/upload/__tests__/sameVisit.test.tsx`, `uploadForm.test.ts`, `uploadSending.test.ts`,
`frontend/src/features/note-review/__tests__/SameVisitDecision.test.tsx`. Existing helpers that uploaded one patient
many times on one day for one provider now give each note its own patient (`tests.builders.patient_named`) or day.

## Amended after review

- **Only decided readings hold, and a note waiting to be read again is never placed.** A note whose PDF was
  replaced, whose provider signed an addendum, or that was sent to be read again (Retry, a new payor, a new visit
  type, a restore to `queued`) keeps its current analysis, so it still counted as read, and Separate visits placed
  it again, which set it `ready` in its old lane on the old document and could auto-approve it. Now a note counts
  for the hold only while it is `ready`, `approved` or `exported` with a current analysis
  (`same_visits.READ_STATUSES`): a note that is `queued`, `reading` or `failed` neither holds its partner nor is
  held, Separate visits refuses such a pair (409; there is no decided reading to judge), and the pair is held again
  once the worker has read it, since the worker places the `ready` partners after every read. Chosen over keeping
  the pair held while one note waits: the waiting note cannot be approved anyway, and a decision taken meanwhile
  would judge a document that is about to be replaced. Placement no longer sets `ready`:
  `placement.refresh_placement` places only a `ready` note, and only the worker's `placement.place_read` turns the
  note it read `ready` before placing it.
- **The reading's patient decides, never the file name alone.** The stored patient comes from the file name and a
  reading keeps it, so "2026-11-25 - Office Visit - 99213.pdf" or a file named for the provider made every such
  note of the day one patient. After reading, two notes are one visit only when the patient each reading found
  agrees (`analyses.report -> patient -> name`, read with the notes in the same query) and the names the notes
  carry agree too (`SameVisit.same_visit_as`); a reading without a patient name holds nothing. The names the notes
  carry must agree as well because they are what the claims carry: two claims under different names are not the
  same claim billed twice. At upload a file name names a patient only when its name part has no document word
  ("visit", "office", "note", "progress", "follow" and the like: `upload_matching.DOCUMENT_WORDS` with the label
  stop words) and is not the name of an active provider of the practice (`upload_matching.file_name_patient`);
  such a name is not stored, so the reading's own name is adopted. The preview's Same visit and the upload's own
  check take page one's labelled patient, else a file name in the documented convention "DATE - LAST FIRST - CPT"
  (`FilenameFacts.conventional`, `upload_matching.conventional_patient`). Notes stored before this keep their
  names; their readings now decide with them.
- **A viewer is told only that a row is a same visit.** Every staff role uploads ([0064](0064-everyone-uploads.md)),
  but the preview named a live note (id, provider, date and file name) of any patient and day to a viewer, who
  cannot open notes. Only note readers (`NOTE_READERS`) get `same_visits` as before; any other role gets at most one
  entry, with the row's own page-one provider and date and no `note_id` or `file_name` (both now nullable in
  `PreviewSameVisit`), so the row still shows Same visit and Upload anyway, without a name or a link.
- **An index for the hold, and the hold read once.** Migration 0045 adds `ix_notes_visit` on notes
  `(practice_id, service_date, provider_id)` with `CREATE INDEX CONCURRENTLY` in an autocommit block, so writes to
  notes go on while it builds (the downgrade drops it the same way); the preview filters practice and date, the
  hold practice, provider and date. `same_visits.open_same_visits_of(db, notes)` reads the same visits of many
  notes in one query and `held_note_ids` names the held ones: `refresh_placement` reads the hold once and hands it
  to auto-approval (`auto_approval.approve_if_eligible(db, note, same_visit=)`), and a bulk approval and each page
  of a round approval read it once for all their notes and pass it to each approval (`approve(..., held=)`),
  instead of once in the pass-over check and again in the refusal. `round_members.excluded_from_bulk` became
  `kept_by_round` (a live round or a closed reading); the hold is the callers'. A note that becomes a same visit
  while a bulk approval runs is held when its partner is read, as a rescan of an approved visit is.
- **Rounds are locked in one order.** Voiding locked the voided notes' rounds in id order and then, while placing
  the partners, each partner's round on its own; the worker did the same after a read. Voiding, restoring, the
  worker and Separate visits now take the partners first (`SKIP LOCKED`) and lock the open rounds of the notes and
  their partners in one call, in round id order (`placement.locked_visit_partners`), before placing anything. A read
  that still meets a deadlock (SQLSTATE 40P01), a serialization failure (40001) or a lock it may not wait for
  (55P03) is tried again later, like a model timeout and within the same attempts (`core.db.is_lock_conflict`,
  `worker.LOCK_CONFLICT_REASON`), instead of failing for good; any other database error still fails the read.
- **Restore answers "another note now holds this PDF" in every case.** The status change is flushed inside the
  `held_files.unless_held` savepoint before anything is read or placed, so a file another note took after the
  restore began is a 409 and the note stays voided; the separate check before it is gone.
- **Replace PDF goes through the same savepoint.** The new SHA-256 is written in `unless_held` before the PDF is
  stored, so a file another request stored in the same moment answers 409 "this PDF is already uploaded as another
  note" (`records.HELD_ELSEWHERE`) and leaves the note and the store as they were. The last item under Not done
  above is done.
- **Bulk approval passes over a note that left the approve lane.** It answered 409 for the whole request after the
  notes before it were approved and committed. It now passes over such a note, as over a held note or one in a
  round, and the screen's "left for review one by one" counts it; a note returned by compliance is still refused
  (409, `RETURNED_ALONE`), now before any note is approved.
- **A Same visit row keeps its provider and date.** The row showed the earlier note in place of the provider, date
  and place pickers, so a wrong guess could not be corrected, and Upload anyway stayed set when the row was moved,
  so it was sent with `upload_anyway` onto another visit. The pickers stay, the note's name and link take the
  billed codes' cell, and moving the row to another provider or date of service clears Upload anyway
  (`uploadEdits.placed`), so a row moved onto another same visit asks again. Changing only the place keeps it: a
  same visit is a provider, a date and a patient.

Files: `backend/alembic/versions/0045_note_visit_index.py`, `backend/app/models/tables.py`,
`backend/app/core/db.py`, `backend/app/codes/billing_codes.py`, `backend/app/worker.py`,
`backend/app/services/same_visits.py`, `placement.py`, `auto_approval.py`, `round_members.py`, `approval.py`,
`round_approval.py`, `separate_visits.py`, `note_voids.py`, `records.py`, `analysis.py`, `upload_matching.py`,
`upload_preview.py`, `uploads.py`, `payers.py` (`usual_payer`, moved from `uploads.py` to keep it within budget),
`backend/app/api/responses/uploads.py`; `frontend/src/features/upload/uploadEdits.ts`, `components/FileRow.tsx`,
`frontend/openapi.json`, `frontend/src/lib/api/schema.ts`.

Tests: `backend/tests/api/test_same_visit_rereads.py` (Replace PDF, a provider's addendum and a read with a new
payor each leave the pair undecided, Separate visits refused and the note unread until it is read, then both held;
placement leaves a `queued`, `reading` or `failed` note as it is), `test_same_visit_reviews.py` (bulk approval
passes over a flagged note and reads the hold once; voiding locks both notes' rounds in one ordered call; a name
from the file name with readings of different patients, or readings without a name, hold nothing),
`test_same_visit_uploads.py` (a viewer's bare flag; files named for the document or the provider name no patient
and are no same visit), `test_job_control.py` (a lock conflict is read again, another database error fails),
`test_note_voids.py` (a restore whose PDF another note holds stays voided), `test_document_replacement.py` (a PDF
another note stored in the same moment is refused and nothing changes), `test_autonomy.py` (the hold is read once
per placement), `backend/tests/services/test_same_visit_rules.py`, `test_upload_matching.py`,
`backend/tests/codes/test_code_libraries.py`, `backend/tests/migrations/test_0045_note_visit_index.py`;
`frontend/src/features/upload/__tests__/sameVisit.test.tsx`. `tests.api.same_visit_helpers` holds the pair
builders, and `quality_helpers.read_note` now reads each note as the patient its file name names.

Amended by [0113](0113-bulk-audit.md): a same visit is held only within one scope, regular work with regular work and an audit project with itself (`Visit.project_id`, `SameVisit.project_id`), so an audit never holds a regular note's approval.

Amended again by [0113](0113-bulk-audit.md) after its review: "already uploaded" is scoped the same way. `held_digests`
and `holder_of` take the note's scope, and `uq_notes_practice_file` gives way to `uq_notes_scope_file` (practice,
project, SHA-256, `NULLS NOT DISTINCT`, live notes; migration 0047), which `held_files.unless_held` names, so a file
stored twice at once in one scope is still answered as already uploaded.
