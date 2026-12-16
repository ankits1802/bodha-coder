# 0129 Visit month and visit week folders in the queue and in a bulk audit project

Date: 2026-12-16

Context: a practice reviews and audits by the month of the visit, not by the upload. A two-year bulk audit holds
thousands of notes and the queue of a busy practice dozens of uploads, so neither reads well as one list or as one
section per upload. This amends [0122](0122-review-queue-batches.md): the queue is no longer grouped by batch by
default.

## Choice

- **A folder is a visit month or a visit week.** A month's id is `YYYY-MM`; a week runs Monday to Sunday and its id
  is the `YYYY-MM-DD` of its Monday. Both come from `Note.service_date`. A week that crosses a month or a year is one
  week ("Nov 30 – Dec 6, 2026", "Dec 28, 2026 – Jan 3, 2027"). Ids are read with date parsing, never a pattern.
- **One grouped query per call.** `GET /api/notes/folders?by=month|week` (month by default) takes every filter
  `GET /api/notes` takes, `batch` and `project_id` included, and answers `{"folders": [{id, start, end, total,
  ready, reading, failed, next_note_id}]}` newest first, `end` inclusive. The figures are the batches' figures:
  `queue_sections` serves both, partitioned by the section key, so batches and folders count and pick the next
  note the same way. `GET /api/audits/{id}/notes/folders?by=` takes the outcome, code and rule filters of the
  project's notes, keeps the project's access checks (auditors only, 404 outside the practice) and answers `total`,
  `billed_higher`, `billed_lower` and `level_correct` per folder.
- **The folder filter is a range.** `GET /api/notes?folder=` and `GET /api/audits/{id}/notes?folder=` limit the
  list, its `total` and its paging to `service_date >= start AND service_date < next start`, so `ix_notes_visit
  (practice_id, service_date, provider_id)` and `ix_notes_project (project_id, service_date)` serve it. The group key
  truncates the date in the select only, as one SQL expression for the select, the group and the order. A malformed
  folder, a week id that is not a Monday and a week past the calendar's end answer 422 with what was wrong.
- **Only `total` follows the folder.** The lane, group, reason and failed counts on the queue page stay those of the
  whole queue under its filters, as they do for a batch.
- **Group by.** The queue's Group by offers Visit month (the default), Visit week and Upload, written into the address
  as `?folders=month`, `?folders=week` or `?folders=upload` and remembered for the person with the lane. The grouping
  is the one remembered key that also comes back when the address names other things but not it, so a link from Today
  (`?lane=coder`), Being read or Upload complete (`?batch=`) opens in the person's grouping instead of resetting it; the
  lane, reason, assignee and provider come back only when the address names nothing, since a link that names a lane
  means that lane alone. An address without `folders` therefore means "the remembered grouping, else Visit month",
  and a link that means months says `folders=month`; both read as months. Upload keeps the batch sections of 0122 as
  they were. The Batch filter stays under every grouping, so the folders can be those of one upload; a batch the
  filters do not list shows the warn alert "That batch has no notes in this view" under months and weeks too. Changing
  Group by clears the open folder, the batch and the page. A bulk audit project's Notes offers Visit month and Visit
  week, and is not remembered, so there no grouping in the address still means Visit month.
- **Which folder is open.** The one in the address (`?folder=`), else the newest. A folder the filters no longer
  list opens the newest, with no alert: unlike a named batch, a month is not something someone sent to the person.
  Only the open folder's rows are asked for and paged.
- **The way back.** Links from the queue to a note (a patient, Review next, Review this month, week or batch) carry
  the lane, the grouping, the folder the note sits in and the Batch filter (`?folders=month&folder=2026-11&batch=R`),
  or under Upload the open batch (`?folders=upload&batch=`). Note review keeps them in its scope: Next and Previous
  list `GET /api/notes` with the same `folder` and `batch`, so they stay inside the folder or batch the person opened,
  and the top bar's Review queue returns there. The header's back link names the note's month or week and opens it
  with its grouping, lane, reason and Batch filter (`/queue?folders=month&batch=R&folder=2026-11`), for a note of
  Earlier notes too, or under Upload its batch as before (`/queue?folders=upload&batch=`). `queueBatchPath` without a
  grouping is unchanged, so Today, Recent uploads and Upload complete still open `/queue?batch=`: the Batch filter
  under the person's grouping, the batch's notes in their months by default.
- **Shared pieces.** `FoldSection` (`components/ui`) draws a batch and a folder alike; `components/shared/visit-folders`
  names folders, reads the grouping and builds the way back; `formatWeekRange` writes a week month first.

## What follows

- No index was added. Besides the two date indexes, a project's folders call runs the per-note lookups of
  `audit_rows`, which `ix_audit_coder_levels_project`, the unique keys of `code_sets (note_id, kind, revision)`,
  `analyses (note_id, revision)` and `suggestions (analysis_id, key)` already serve, as they do for its figures.
