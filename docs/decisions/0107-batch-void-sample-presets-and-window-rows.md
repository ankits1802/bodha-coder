# 0107 Void a whole batch, sample presets, and repeat-visit windows on one line

Date: 2026-12-09

Context: in a call a physician uploaded a note by mistake and asked for a way to clean up a whole batch;
voiding meant opening each note or ticking them in the queue. The owner approved three admin changes in the
design canvas of 7 December (Void a batch; Presets for the human check, windows on one line): a void for the
whole batch from Recent uploads, presets for the two sample shares of the Review workflow panel ([0088](0088-colour-groups-sampling-and-provider-level-steps.md)),
and the Repeat visits panel ([0091](0091-repeat-visit-windows.md)), whose number fields each took a full-width
line with its words below it, because `Input` always carries `w-full` and a `w-20` beside it lost.

## Choice

- **One endpoint, the single-note rule.** `POST /api/batches/{id}/void` `{reason}` (admins only, in the
  route guard and again in `services.batch_voids.void_batch`). The batch void is the single-note void
  ([0038](0038-seven-year-retention-and-tamper-evidence.md)) applied to each note of the batch: the same
  refusals (`note_voids.void_refusals`, now the one home of the rule, which `void_notes` also uses), the same
  record per note (status `voided` with the earlier status, `voided_at`, `voided_by` and the reason; queued
  analyses superseded; one `note_changes` row; one `voided note` access-log line; the note's round membership
  released, a sample replaced as before). Nothing is deleted.
- **Partial, not all or nothing.** `void_notes` refuses the whole request on the first refused note; the batch
  void voids every note it may and answers `voided`, `already_voided` and `refused` with each refused note's
  reason, because a batch uploaded by mistake should not wait for one note with an open request. The
  refusals the single-note rule has today are a note being read (`reading`) and an open provider request
  (`provider_request`); the coder-only refusal of a read note cannot arise for an admin. An admin may void
  an approved or exported note today, so the batch void does too; it adds no refusal of its own.
- **Idempotent.** A note already voided is reported under `already_voided` and left untouched: its first reason,
  time and person stay. The activity row `batch voided` ("batch {id}: 2 voided, 1 refused (Uploaded by
  mistake)") is written only when a note was voided, so a second call writes nothing and answers the same
  refusals.
- **Three reasons, as codes.** The body takes `uploaded_by_mistake`, `wrong_provider_or_date` or
  `uploaded_twice`, the three the design offers; each note stores the label ("Uploaded by mistake") as its void
  reason, so the note's history and its voided line read as for a reason typed by hand. Codes keep the API
  typed and the reasons countable; free text stays on the single-note void.
- **Locks.** One transaction: the batch is read (batches are append-only, so it is not locked), its notes are
  locked `FOR UPDATE` in id order, then `round_members.lock_open_rounds` locks the open rounds those notes
  belong to in round id order, before any note is voided. Voiding several notes used to lock their rounds in
  note order, so two such voids could take two rounds in opposite orders; `void_notes` now takes the same
  path. The open-request check is one query for all the notes.
- **The screen.** Recent uploads on Upload notes gives admins a `···` menu per row (Open in the review queue,
  Void batch… in the bad text colour). The dialog names the batch (provider, date of service, note count, who
  uploaded it and when), offers the three reasons with Uploaded by mistake chosen, and Void N notes as the
  danger button, as every other void in Bodha, N being the batch's notes not voided. Afterwards an ok alert counts the notes voided and a warn
  alert counts each kind refused; the list reloads, and a batch with no live note leaves it.
- **Sample presets.** Sample of level-correct notes and Sample of billed-lower notes become a segmented
  control 2% · 5% · 10% · Other. Other shows the compact number field with "%", keeps the current share until
  it is changed, and stays chosen while its number happens to match a preset; a stored share that is not a
  preset opens on Other. The API and its limits (0 to 100 for the samples, 50 to 100 for the pass mark) are
  unchanged; the pass mark stays a number field, now a row with its label on the left like the others.
- **Windows on one line.** `NumberInput` (`components/ui/Input.tsx`) is a compact field, 4 rem, right-aligned,
  tabular, without spin buttons, that does not take `w-full`. Each window reads "[4] visits within [7] days" with
  Remove at the right of the same line; on a narrow screen Remove wraps first, then "[7] days" below "[4] visits
  within". The fields keep their names ("Visits, window 1", "Days, window 1").

## Not changed

- The single-note void and restore, their roles and their answers.
- Restore stays one note at a time; there is no "restore batch".
- The Review workflow API and the repeat-visit settings API.

## Amends

- [0038](0038-seven-year-retention-and-tamper-evidence.md): a batch can be voided at once, by an admin, with one
  of three reasons; notes the single-note rule refuses are left as they are.
- [0088](0088-colour-groups-sampling-and-provider-level-steps.md): the sample shares are chosen as presets or
  Other, not typed in three fields in a row.
- [0091](0091-repeat-visit-windows.md): each window is one line of compact fields.

## Amended after review

A review of the change found three faults. Each is fixed as follows.

- **One click voided billed claims.** The batch void now refuses a note whose status is `exported`, with the
  reason `exported` (`batch_voids.ALREADY_EXPORTED`, in `BATCH_REFUSALS` and the API's `RefusedNote.reason`):
  its claim has left Bodha, and a batch uploaded by mistake should not take billed claims with it. "Adds no
  refusal of its own" above no longer holds for exported notes. Approved notes are still voided. The single-note
  void keeps its own rules: an admin can still void an exported note on its own, with a reason typed by hand.
  The dialog says, above the reasons, how many notes are already exported and will not be voided and how many
  are approved and will be voided (warn alerts from the row's `counts`), and its button counts the notes not
  exported ("Void 5 notes", disabled when none is left); afterwards a warn alert counts the notes refused as
  already exported.
- **The void and the worker could deadlock.** The void locks the batch's notes, then supersedes their queued
  analyses; the worker's claim locked a queued analysis, then updated its note. In opposite orders, Postgres
  aborts one of the two. `analysis.claim_next` now takes the analysis and its note in one
  `FOR UPDATE OF analyses, notes SKIP LOCKED` and moves to the next candidate when either is held, so a claim
  never waits on a note; the passed-over read is claimed on a later poll. A rarer cycle, the worker holding the
  note it read while `repeat_visit_refresh.rederive_repeat_visit` waited for a later visit of the same patient
  that the void held, is gone too: that lock is now `SKIP LOCKED`, and a note another transaction holds keeps
  its repeat-visit finding until the next refresh (its own read, a read or billed-code edit of an earlier
  visit, or saving the repeat-visit settings, which passes over a held note the same way).
- **A lost claim stopped the worker.** A database error while claiming (`DBAPIError`, which covers a deadlock
  or a dropped connection, or an `OSError` from the connection) escaped `process_one` and ended every loop of
  the worker. It is now logged by its type only, rolled back, and the loop polls again after its usual wait.
  The stale-read recovery loop runs under the worker's `every` like the other jobs, so an error there is logged
  and retried too.
- Tests: `backend/tests/api/test_batch_voids.py` (an exported note refused, the rest voided),
  `test_job_control.py` (a claim passes over a note another transaction holds and takes the next; a deadlock
  or a dropped connection while claiming leaves the worker reading), `test_repeat_visits.py` (a later visit
  another transaction holds is passed over and caught up when the settings are saved);
  `frontend/src/features/upload/__tests__/VoidBatch.test.tsx` (the counts in the dialog, the button, the
  refusal).
