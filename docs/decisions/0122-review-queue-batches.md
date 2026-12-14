# 0122 The review queue in batches: one upload run is one named batch

Date: 2026-12-14

Context: on the call of 14 December Dr A K asked for the queue to be headed by batch, each header naming who
uploaded it and on which day ("whichever we are working on remains open, the others minimize"), for the way back from a note to return to its batch, for the suggested visit code to come first, for a
test batch to be cleared in one step, and for a note that fails to read to say so in its row instead of looking like
one still reading. Until now a "batch" was a `batches` row: one provider, date of service, place and visit type of
an upload, so one upload of a day's notes made several of them, and the queue could only show one such group behind
"One batch" with no name. The owner decided that a batch is one upload run, named "<uploader's first name>'s batch ·
<d Mon>" until someone renames it.

## Choice

- **A batch is an upload run.** Migration 0050 adds `upload_runs`: the run's id, the practice, the channel
  (`upload`, `email`, `folder`, `ehr`), who uploaded it, the bulk audit project, the practice-local day of a system run
  and a nullable `name`. An upload's run id is the one the browser already sends with every part of a large upload
  ([0101](0101-large-uploads.md)), or a new one when it sends none; the server keeps the row on the first part and
  refuses a run id that belongs to another person, practice or project. Every `batches` row of the run carries it in
  `upload_run`, set when the row is written, so the append-only `batches` table never changes. 0050 writes a run for
  every upload run already in `batches`.
- **Email intake, the watched folder and EHR pulls make one batch per channel and practice day.** `system_run` finds
  or adds the day's run under a unique index, so two deliveries of the same morning share "Email intake · 14 Dec",
  "Watched folder · 14 Dec" or "EHR pull · 14 Dec". Only a browser upload resumes a run (`uploads._run_so_far`): a
  later email that day does not join the earlier one's `batches` rows or change how its duplicates are counted.
- **Older notes are Earlier notes.** A note whose `batches` row has no run (uploads before 0041, and intake before
  0050) falls under one group with the id `earlier`, listed last. It cannot be renamed or voided as a batch.
- **One expression decides a note's batch.** `upload_runs.batch_key()` (the run of the note's `batches` row in the
  same practice, or none) is used by the list filter, the counts, each row's `batch_id` and the note's detail.
- **The queue asks for the batches, then for the open batch's rows.** `GET /api/notes/batches` takes the queue's
  filters and answers each batch newest first, Earlier notes last: `id`, `name`, `uploaded_by_name`, `uploaded_at`,
  `total`, `ready`, `reading` (queued or reading) and `failed` under those filters, `next_note_id` (the first ready
  note in the queue's order), `renamable` for the person asking, and `counts` (every live note of the batch by status,
  whatever the filters, for the void dialog). `GET /api/notes` takes `batch=<id|earlier>` in place of the old
  `batch_id` filter on one `batches` row, which nothing uses any more; without it the list is unchanged, since note
  review reads it for next and previous. Rejected: deciding the open batch on the server (two meanings for one list)
  and keeping the old group filter beside the new one.
- **Which batch is open.** The batch in the address (`?batch=`), which the back link from a note and Upload complete
  set; else the newest batch with a note ready; else the newest. Its chevron folds it in place; another batch's
  chevron, the Batch filter (Every batch, then each batch) or a saved view puts that batch in the address. Saved
  views store `batch` with the other filters.
- **Rename.** `PATCH /api/batches/{id}` `{name}`: the uploader, any admin or coder (the run's practice only),
  trimmed, 1 to 80 characters. The stored name replaces the default for everyone; `activity` records "batch renamed"
  with the run's id and never the name, which is free text.
- **Void all notes.** The batch void of [0107](0107-batch-void-sample-presets-and-window-rows.md) takes a run's id as
  well as a `batches` row's: admins only, with the same reasons, exported notes, notes being read and notes with an
  open provider request left alone. Its dialog moved to `components/shared/batch-void` so Recent uploads and the queue
  use one build. Download batch report is not offered: no report exists for a run.
- **Upload history, Upload complete and Today open the upload's whole batch** (`run_id` on their rows and on the
  upload's answer), so Upload complete always offers Open in the review queue once a note was accepted.
- **The row.** `visit_code` is Bodha's visit level as bulk audit reads it (the kept code for a level Bodha agrees
  with, the suggested one otherwise) and leads the Suggested cell in a dark chip, before one more code and "+N".
  `failure` is the latest failed read in a few words ("timed out", "storage or network error", "reading stopped",
  "model quota reached", "unexpected error", or the reason itself), shown as "Couldn't read · timed out" with Read
  again (`POST /api/notes/{id}/retry`, admins and coders, as on the note page).
- **The way back.** `NoteDetail.batch` is `{id, name}` or null; note review's header leads with "‹ <batch name>" to
  `/queue?batch=<id>`, keeping the lane, reason and project the note was opened with.

## What follows

- The top bar's "Review queue" link and next and previous in note review still follow the lane and project, not the
  batch; moving them belongs with note review.
- A rename is a plain update of `upload_runs.name` (written once for every other column, never deleted), not an
  append-only record: a batch's name is a label, not a decision about a note.
- 0050 does not write runs for intake notes taken before it; they stay Earlier notes.
