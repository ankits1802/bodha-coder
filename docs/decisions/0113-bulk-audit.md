# 0113 Bulk audit: a provider's past charts read and reported, never sent back to the provider or billed

Date: 2026-12-13

## Context

A practice must audit one provider's past charts (about 10,000 notes over two years, kept as one folder per
month) and, each quarter, every 99310 of the providers whose 99310 share of subsequent nursing facility visits is
too high (the finance team's quarterly report). These audits are one-off: the notes are read and reported, and
nothing ever goes back to the provider. The reading, the findings, sampling and the visit-level logic stay as
they are. Until now every uploaded note entered the regular work: the queue, Today, the morning email, rounds,
auto-approval, requests to the provider and the billing export.

## Choice

- **Projects.** An audit project (`audit_projects`) belongs to a practice: name, provider, dates of service
  (from, to), billed codes (`null` for every visit, or a list such as `["99310"]`, CPT or HCPCS only, at most 20),
  created by, status `open` or `closed` with `closed_at` and `closed_by`. Its identity columns are written once
  (`bodha_write_once`) and a project is never deleted (`bodha_no_delete`); closing is the only change. Notes uploaded
  into a project are ordinary notes tagged with it (`notes.project_id`); they are read by the same worker, metered
  as a chart like any other and counted in HQ spend with their practice and provider. Admins and compliance work in
  the area (`core.roles.AUDITORS`, the same people as `COMPLIANCE`); every other role is refused on the server
  (`audit_projects.refuse_non_auditor`), including a coder sending files to `POST /api/uploads` with a project.
- **One guard, failing closed.** `services/audit_guard.py` holds the rule once: a note with a project is an audit
  note. `refuse_audit_note(note)` (409, `AUDIT_NOTE_REFUSAL`) is called where a request or a claim is created:
  `addenda.send_request` (Ask for addendum, compliance's ask, Ask again), `level_changes.level_request` (the level
  change asked at approval), `level_followups.ask_for_addendum` (the request Bodha sends after a provider chooses an
  addendum), and `approval._signed_approval` (Approve, compliance Confirm and Keep, each note of a bulk approval,
  each note of a round approval). Its SQL forms keep audit notes out wherever requests or notes are gathered to be
  sent, shown or billed: `requests_outside_audits()` in `provider_messages.plan_for` (every message to a provider:
  sent now, the 09:00 daily message, reminders), `reminders._first_open` (Remind and Remind all), `attention._unanswered`
  (the morning email's Provider waits and `mark_escalated`), `provider_links.open_requests`, `waiting_requests` and
  `link_requests` and `provider_session._recent_level_answers` (My notes, the provider's note page and the secure
  link); `outside_audits()` in `provider_home.level_correct_in_month` (My notes' Done this month),
  `claim_exports.approved_unexported` (CSV, claim lines and 837P) and `billing._billing_query` (Ready to bill).
  `auto_approval` never takes an audit note (`is_audit_note`). The guard is the only check; nothing relies on the
  creation refusals alone, and each path has a test that seeds a request or an approved state directly.
- **Approval and export: never.** Audit notes are reviewed, never approved and never exported as claims: the past
  claims were billed long ago, and approval signs "I approve this claim as coded" for billing. A coder or compliance
  may still open the note, read the findings and record decisions.
- **Out of the regular work.** After reading, an audit note takes no lane (`placement._place_for_audit`: lane and
  reason empty, never sampleable, the level group kept, the headline Billed too high, Billed too low, Level correct
  or Visit level not confirmed) and is never auto-approved. `outside_audits()` also keeps audit notes out of the
  queue and its counts (`worklists.queue_query`, `_ready_counts`, `failed_count`, `compliance_patterns`), Today's Level
  correct this week, the morning email's counts (`digests._assigned_counts`, `attention` unassigned, compliance
  overdue and failed reads) and Insights (`insights`, `level_mix`, `em_mix`, `provider_month`), which describe the
  practice's regular work. A backfill of 10,000 notes, overdue on arrival ([0101](0101-large-uploads.md), Not done),
  so never floods the queue or the morning email. Today's Being read and Recent uploads still list the batches, by
  upload time: they report uploads, not work.
- **Same visit within one scope.** A visit is held as a same visit only against notes of the same scope: regular
  work with regular work, a project with itself (`Visit.project_id`, `SameVisit.project_id`; `sees` and
  `same_visit_as` compare it). An audit note never holds a regular note's approval, and a regular upload is never
  left out because an audit read the same visit. The upload's own checks are otherwise the same: a file whose bytes
  a live note anywhere in the practice holds is already uploaded and left out, as the design shows ("12 already
  uploaded, left out"); a project does not adopt notes the practice already holds.
- **Upload by folder, through the existing pipeline.** `POST /api/uploads/preview` and `POST /api/uploads` take an
  optional `project_id` (an open project of the practice, 404 otherwise, 409 when closed). The preview then scopes
  same visits to the project; the upload (`audit_uploads.upload_into_project`) refuses a file or a default placed on
  another provider (422), places every file under the project's provider, leaves out a file none of whose billed
  codes the project reads and names it in `UploadResult.outside_codes`, and stores the rest through
  `uploads.create_upload(..., project_id=)`: the same preview, chunked sends, upload runs, duplicate and same-visit
  checks of [0101](0101-large-uploads.md) and [0109](0109-same-visit-duplicates.md). The date of service is read from
  page one as it is today. The project's dates are not enforced at upload: they describe the audit and bound the
  practice share it is compared with. On the screen, the upload is a mode of the upload feature (Choose folder takes
  a folder of month folders through `webkitdirectory`; each file's folder is its parent folder, its path below the chosen
folder since [0116](0116-project-notes-through-review.md)), so the pipeline is
  reused rather than copied or imported sideways.
- **Report.** `GET /api/audits/{id}` computes, when asked, the notes and those read, failed and still to read, Level
  correct (of the notes with a visit level), Billed higher, Billed lower, Claims to revert, coder agreement, the
  minutes left (the reads finished for the project in the last 30 minutes against the notes still to read; none when
  nothing finished), the billed codes present and the flags. Claims to revert is the Medicare national estimate
  (`estimates.estimate_difference`) of the billed visit code against Bodha's for each note billed higher, nothing
  else on the claim; a date with no fee schedule (before 2026) is counted as not priced, never as $0. Bodha's level
  is the visit finding's suggested code, the billed code when it was kept, and none when Bodha could not confirm.
  `GET /api/audits/{id}/notes?outcome=&code=&offset=` pages the notes 50 at a time, filtered by outcome and billed
  code, each with its decision making and the MDM elements (needed, shown, met) and reasoning from the visit
  finding. `GET /api/audits/{id}/report` is a CSV: summary rows, then one row per note (date of service, patient,
  billed level, Bodha level, coder level, difference in dollars, note id); cells are guarded against formulas
  (`billing.safe_cell`). Opening a project, listing its notes and exporting are each written to the access log with
  counts only.
- **Coder levels.** `POST /api/audits/{id}/coder-levels` takes a CSV (at most 2 MB and 20,000 rows, UTF-8) with a
  code column and either a file name column or patient and date-of-service columns (ISO, M/D/YYYY or D Mon YYYY).
  A row matches the one project note of that file name, else the one note of that patient (0109's same-patient rule)
  on that day; two candidates match neither. Only matched values are kept, as append-only rows
  (`audit_coder_levels`: note, code, import id, who); the file is not stored. A later import adds rows and the latest
  per note counts. A code that is not an E/M code is counted invalid.
- **Flags.** `services/visit_patterns.py` holds both flags for projects and for regular work. Patients seen often:
  six or more visits (`SEEN_OFTEN_VISITS`, a constant: the number the practice gave) by one provider in one calendar
  month, patients grouped by 0109's same-patient rule on the notes' names and birth dates. The passage index's
  `patient_key` is not used: passages are pruned after 180 days, so a two-year audit would lose its early months.
  99310 share: the visits billed 99310 over every subsequent nursing facility visit (99307 to 99310), counted from the
  visit finding's billed code of read notes in SQL, by provider and month. A provider stands In range up to five
  points above the practice (`ABOVE_MARGIN`), Above practice beyond that (warn), and Above practice in red at twice the
  practice's share or more (`FAR_ABOVE_RATIO`); fewer than ten visits (`MIN_SHARE_VISITS`) is Few visits. On a project
  the share is the project's own notes against the practice's regular work over the project's dates, shown only for a
  project of every visit (a project of 99310 only holds nothing else). Insights' Visit levels tab
  (`GET /api/insights/visit-levels?period=month|quarter&value=`) shows both for regular work by month or quarter, for
  admins and compliance only, since it names patients.
- **Screens** ([DESIGN, Bulk audit](../DESIGN.md#bulk-audit)): Bulk audit in the sidebar after Review queue for
  admins and compliance; `/audit` (projects), `/audit/new`, `/audit/{id}` and `/audit/{id}/upload`; Visit levels as an
  Insights tab. The design's "No requests, reminders or My notes" beside Provider not contacted is left out as helper
  copy; the status itself is shown on the new project form, the project and in note review, where Ask for addendum,
  Approve and Flag are hidden for an audit note.

## Follows

- **Migration 0046** (after 0045): creates `audit_projects` and `audit_coder_levels` with their triggers and grants
  (`SELECT, INSERT` and `UPDATE (status, closed_at, closed_by)` on projects, `SELECT, INSERT` on coder levels), adds
  `notes.project_id` (nullable; the foreign key added `NOT VALID`, then validated) and builds `ix_notes_project` on it
  for the rows that have one `CONCURRENTLY`, outside the transaction. The practice purge removes coder levels before
  notes and projects after notes, before providers. The downgrade refuses while a project exists.
- API: `/api/audits` (list, create), `/api/audits/{id}` (detail), `/close`, `/notes`, `/report`, `/coder-levels`,
  `/api/insights/visit-levels`; `UploadResult.outside_codes`; `NoteHeader.project` (`NoteProject`, id and name).
- `core.calendar.quarter_of` and `quarter_bounds` join `month_of` and `month_bounds`.
- Not done: **spend by project** in HQ: the spend rows are grouped by practice and provider, and a project breakdown
  needs a third grouping through `SpendRow` and the HQ page; audit reads are in their practice's and provider's spend
  as charts today. **Notes the practice already holds** are not added to a project; an audit of visits already read in
  regular work is read from Insights' Visit levels and the queue. **An inactive provider** cannot be audited: the
  upload refuses inactive providers. **Due dates** of audit notes are left as the upload sets them; they are out of the
  queue, so nothing is overdue in the regular work.

Amends [0041](0041-streamlined-navigation-and-first-day.md) (a Bulk audit entry for admins and compliance, an Insights
tab Visit levels), [0082](0082-provider-requests-that-respect-the-provider.md) (no request, message, reminder or
escalation for an audit note), [0101](0101-large-uploads.md) (an upload may name a project; audit notes stay out of
the queue) and [0109](0109-same-visit-duplicates.md) (a same visit is held only within its scope).

## Files

`backend/app/models/quality.py`, `models/tables.py`, `alembic/versions/0046_bulk_audit.py`, `core/roles.py`,
`core/calendar.py`; `backend/app/services/audit_guard.py`, `audit_projects.py`, `audit_uploads.py`,
`audit_reports.py`, `audit_notes.py`, `audit_views.py`, `coder_levels.py`, `visit_patterns.py`,
`visit_level_shares.py`, and the guarded `addenda.py`, `level_changes.py`, `level_followups.py`, `approval.py`,
`auto_approval.py`, `placement.py`, `provider_messages.py`, `reminders.py`, `attention.py`, `provider_links.py`,
`provider_session.py`, `provider_home.py`, `billing.py`, `claim_exports.py`, `worklists.py`, `digests.py`,
`today_figures.py`, `insights.py`, `level_mix.py`, `em_mix.py`, `provider_month.py`, `same_visits.py`, `uploads.py`,
`upload_preview.py`, `note_view.py`; `backend/app/api/routes/audits.py`, `routes/uploads.py`,
`responses/audits.py`, `responses/uploads.py`, `responses/notes.py`. `frontend/src/features/audit`,
`features/upload` (`NewProjectScreen`, `ProjectUploadScreen`, `ProjectUploadWorkspace`, `ProjectFiles`, `ProjectForm`,
`projectFolders.ts`, `projectDraft.ts`, `useProjectUpload.ts`, `uploadReferences.ts`, and the project scope through
`useUploadEntries`, `useUploadSending`, `uploadSending`, `uploadEntries`, `FilePicker`, `UploadBar`),
`features/insights` (`VisitLevelsScreen`, `ProviderShares`, `visitLevelText.ts`), `features/note-review`
(`permissions.ts`, `components/AuditLine.tsx`, `ReviewHeader.tsx`), `components/shared/visit-patterns`,
`components/ui/Disclosure.tsx` (`marker`), `components/ui/DownloadButton.tsx` (`variant`), `lib/api/audits.ts`,
`lib/roles.ts`, `lib/paths.ts`, the sidebar and tour.

## Tests

`backend/tests/api/test_audit_provider_guard.py` (ask, compliance's ask and ask again refused with nothing sent; the
level request and Bodha's follow-up refused; a request seeded on an audit note never mailed now or at 09:00, never
reminded or escalated, and absent from My notes, the note page and the secure link, nor counted in Done this month),
`test_audit_claim_guard.py` (no lane, never sampled, out of the queue; approve, bulk approve and compliance Confirm
refused; auto-approval passing over a note it takes once the project is removed; an approved audit note never in the
export or Ready to bill), `test_audit_projects.py` (roles, validation, the code filter at upload, the fixed provider,
a closed project, the purge), `test_audit_reports.py` (figures and the Medicare difference against the fee schedule,
the notes filters and the reasoning, the CSV and its access entry, coder levels by file name and by patient and day,
patients seen often, Visit levels counting regular work only), `backend/tests/services/test_visit_patterns.py`,
`test_audit_rules.py`, `backend/tests/core/test_calendar.py` (quarters),
`backend/tests/migrations/test_0046_bulk_audit.py`; `frontend/src/features/upload/__tests__/projectFolders.test.ts`,
`projectDraft.test.ts`, `frontend/src/features/audit/__tests__/auditFacts.test.ts`, `ProjectsScreen.test.tsx`,
`AuditNoteRow.test.tsx`, `frontend/src/features/insights/__tests__/visitLevels.test.tsx`,
`frontend/src/features/note-review/__tests__/auditLimits.test.tsx`, the sidebar, tab and tour tests; the browser
journey `frontend/e2e/journeys/bulk-audit.spec.ts` (create a project, choose files, read, the report and its
download, note review without Ask for addendum) with the `audit-day` seed, and `/audit/new` in the accessibility
sweep.

## Amended after review

Date: 2026-12-13

The branch was merged with the visit-level engine ([0110](0110-visit-level-fixes-of-12-december.md)), parallel
reading ([0111](0111-parallel-reading.md)) and the note review screens ([0112](0112-note-review-after-12-december.md))
first. The screens' components were kept and the audit pieces stay on them: **Provider not contacted** with the
project link in the review header, and Ask for addendum, Approve and Flag hidden for an audit note
(`permissions.withAuditLimits`). The `marker` this record gave `components/ui/Disclosure` was dropped in the merge:
0112 makes every disclosure end in a down chevron that turns over as it opens, so the bulk audit and Visit levels
rows need nothing of their own.

An independent review then found eleven faults. Each is fixed as follows.

- **Dates of service before 2025-10-01 failed after the paid read.** Only the FY 2026 and 2027 ICD-10-CM releases
  were loaded, the release was looked up after the model call, and about 40% of a two-year audit is older.
  - The public CMS FY 2025 release is vendored (`icd10cm_2025`, valid for dates of service 2024-10-01 to
    2025-09-30) in the format of the 2026 files by a new `tools/vendor_icd.py`, which rebuilds the 2026 artefact's
    content byte for byte from the CDC order file it came from. Its FY 2025 Excludes1 and manifestation conventions
    (`icd10cm_conventions_2025`) come from the CMS tabular XML through the existing tool, because the conventions
    load every release in `RELEASES`. The 2025 Medicare fee schedule (RVU25D, the October 2025 release, one
    conversion factor 32.3465) is vendored through `tools/vendor_pfs_rvu.py`, which now takes a year with one
    conversion factor and a source page of its own; the 2026 manifest it rebuilds is unchanged. Sources, file
    names and SHA-256 values are in [0002](0002-reuse-chartmate.md), [0081](0081-medicare-2027-changes.md) and the
    manifests. 2025 claims to revert are now priced; before 2025 they stay not priced.
  - `icd.code_set_gap` is the one wording: "No code set for dates of service before 1 Oct 2024" (or after
    30 Sep 2027). `IcdCatalog.for_service_date` raises it, and `analysis._read_inputs` takes the release before the
    model call and carries it to the findings, so such a read fails at once, unpaid, as a permanent failure that is
    never retried. `uploads.grouped_files` refuses such a date (422 naming the file) for every person's upload, a
    project's included, and the preview names the gap per file (`FilePreview.code_set_gap`); the screen leaves the
    file out as **No code set**, with the reason, and takes it back if its misread date is corrected. Email, the
    watched folder and the EHR are not refused at intake; their reads fail before the model call.
  - The report counts failed notes and their reasons: `GET /api/audits/{id}` adds `failures` (each reason with its
    notes) and the screen folds them under the progress bar; the CSV adds `notes_failed`, `notes_to_read` and one
    `failed_because` row per reason. A project with failed notes and none left to read is `incomplete` (**Not all
    read**), never `ready`. The billed level is the visit finding's billed code, else the first E/M code of the
    latest uploaded billed codes, so a failed or unread note still shows what was billed.
- **Read N again re-queued audit failures.** `review_actions.retry_failed` without ids now takes `outside_audits()`
  and orders by due time before its limit of 500; named notes, an audit note among them, are still read again, so
  one failed audit note can be retried from note review.
- **A PDF an audit held blocked it in regular work.** "Already uploaded" is scoped as the same visit is: regular
  work is one scope and each project another (`audit_guard.in_scope`, `held_files.held_digests(..., project_id=)`
  and `holder_of`, used by uploads, the preview, Replace PDF and the EHR pull, which is regular work). The unique
  index `uq_notes_practice_file` gives way to `uq_notes_scope_file` on `(practice_id, project_id, file_sha256)`
  `NULLS NOT DISTINCT` for live notes (migration 0047), and `HELD_FILE_INDEX` names it. This replaces "a file whose
  bytes a live note anywhere in the practice holds is already uploaded" above: a file regular work holds can now be
  read into a project, and the reverse. Remittance matching never takes an audit note.
- **CSV numbers became text.** Money went through `billing.safe_cell`, which quotes a value starting with "-".
  `audit_notes.report_cell` passes integers and decimals through as numbers and guards every text cell; the
  differences and the total to revert are written as decimals. The test checks every column of every row.
- **Regular reads waited behind a backfill.** Within a practice, regular notes are claimed before audit notes
  (`job_control.regular_first`), in `fair_candidates` and in the fallback of `analysis.claim_next`, which is the
  common path when many readers run; the practice with the fewest reads running still goes first.
- **Migration safety.** 0046 is now one cheap transaction: the tables, triggers, grants, the purge steps, the
  nullable column and its foreign key `NOT VALID`; a failure rolls it back whole. The new migration **0047**
  (after 0046) installs the guard of the last item, then, each step on its own outside a transaction, validates
  the key, builds `ix_notes_project` (`project_id, service_date` for project notes), `ix_notes_regular_work`
  (`practice_id, status, lane, due_at` for regular notes) and `uq_notes_scope_file` `CONCURRENTLY IF NOT EXISTS`,
  dropping first an index a failed build left invalid, and drops `uq_notes_practice_file` `CONCURRENTLY IF EXISTS`.
  A run again after a failure completes it. Its downgrade puts the practice-wide index back and refuses while a
  project exists. Migration tests record each step in the style of 0045.
- **Performance at 10,000 notes.** Coder levels are matched among the notes of the row's day, not every note. The
  project list and the project's figures come from one grouped query (`audit_rows.visit_groups`: counts by
  project, status, outcome, levels, place and year; Claims to revert priced once per group). The notes table is
  filtered, counted and paged in SQL along `ix_notes_project`. Patients seen often drops provider months under the
  threshold in SQL and groups patients on name tokens taken once per visit, compared only with patients sharing a
  token; the result is the same as the pairwise rule. The repeat-visit settings refresh reads regular notes only.
  `requests_outside_audits()` is a correlated `NOT EXISTS` on an aliased note instead of `NOT IN` over every audit
  note. The queue's counts already filter `project_id IS NULL`; `ix_notes_regular_work` lets them skip audit notes.
- **Audit reads leaked into regular work.** The morning email's new copied-text patterns and outside-AI counts
  ignore audit notes: an audit note never sets a cluster's `flagged_at`, and `count_new_outside_ai` counts regular
  notes. Copied text, repeat visits and the later-visit refresh compare a note only with notes of its own scope, as
  same visits do, so a regular note's findings never come from an audit and an audit read never re-derives a
  regular note. The Compliance copied-text month report and its outside-AI list are unchanged; see Not done.
- **Two guard tests passed without their guard.** The escalation test now links the request to an asked message
  60 hours old with its expiry ahead, proves nothing is escalated, and then escalates it once the note leaves its
  project. The ready-to-bill test approves a regular note through the API, sees it in Ready to bill and the export
  query, attaches it to a project and sees it gone, then detached sees it back.
- **Coder levels upload.** The route stops a body over 2 MB plus a 64 KB form envelope while it streams in (413,
  `max_body_size`, as the uploads do); a NUL byte or a field past the CSV field limit is 422 "the coder file cannot
  be read as CSV: save it again as CSV with one row per note"; rows are counted while read.
- **Structural guard.** Migration 0047 adds `bodha_refuse_audit_note()` and the `BEFORE INSERT` trigger
  `bodha_audit_note_refused` on `addendum_requests`, `approved_claims` and `claim_export_items`: an insert for a note
  with a project is refused unless the session is in maintenance, like every other Bodha trigger.
  `claim_snapshots.write_snapshot` refuses an audit note before it builds anything. Tests seed requests on a note
  before it joins its project, as a request made before an audit would be.

Not done: the Compliance copied-text month report (`copied_text_report`, `outside_ai_report.outside_ai_notes`) still
lists clusters and notes an audit read; it describes passages, which are indexed for every read note. ICD-10-CM
releases before FY 2025 are not vendored; a two-year audit reaching further back fails those notes at once with the
reason. `is_icd_shaped` still does not take FY 2026's `QA0` category, which `tools/vendor_icd.py` reads.

Files: `tools/vendor_icd.py`, `tools/vendor_pfs_rvu.py`, `backend/app/codes/data/icd10cm_2025.*`,
`icd10cm_conventions_2025.*`, `pfs_rvu_2025.*`, `codes/icd.py`, `codes/fees.py`,
`alembic/versions/0046_bulk_audit.py`, `0047_bulk_audit_indexes.py`, `models/tables.py` (`RateEvent` moved to
`models/accounts.py` to keep the file in budget), `services/audit_rows.py`, `audit_reports.py`, `audit_notes.py`,
`audit_views.py`, `coder_levels.py`, `audit_guard.py`, `held_files.py`, `upload_results.py`, `uploads.py`,
`upload_preview.py`, `records.py`, `ehr_documents.py`, `remittance_matching.py`, `analysis.py`, `job_control.py`,
`review_actions.py`, `copied_text.py`, `repeat_visits.py`, `repeat_visit_refresh.py`, `outside_ai_report.py`,
`visit_patterns.py`, `claim_snapshots.py`, `api/routes/audits.py`, `responses/audits.py`, `responses/uploads.py`;
`frontend/src/features/audit` (`ProjectFigures`, `auditFacts`, `strings`), `features/upload` (`uploadEntries`,
`uploadEdits`, `projectFolders`, `FileRow`, `FileStatusCell`, `FileSummary`, `ProjectFiles`, strings).

Tests: `backend/tests/codes/test_code_libraries.py`, `test_fees.py`, `tests/services/test_audit_rules.py`,
`tests/api/test_audit_scope.py`, `test_audit_code_sets.py`, `test_audit_reports.py`, `test_audit_claim_guard.py`,
`test_audit_provider_guard.py`, `tests/migrations/test_0046_bulk_audit.py`, `test_0047_bulk_audit_indexes.py`;
`frontend/src/features/audit/__tests__/ProjectProgress.test.tsx`,
`frontend/src/features/upload/__tests__/uploadEdits.test.ts`, `projectFolders.test.ts`.

Amended by [0114](0114-note-size-assignment-and-cost-alert.md): a note of a bulk audit is never assigned automatically
and is not counted as a coder's open notes; a project upload leaves out a file over the size limit before reading it
and counts files left out on page one as too large or unreadable.

## Amended 2026-12-13: an audit note is refused before the sender's role

The first CI run of the merge found that compliance asking on an audit note was answered 403 by the sender check
(`compliance_queries.refuse_query_sender`: compliance asks only from the compliance lane, and an audit note takes no
lane), so the audit guard this record names for compliance's ask was never reached. `addenda._askable_note` now calls
`refuse_audit_note` right after it finds the note, before the voided, role and question checks, so Ask for addendum
and Ask again answer every sender the same 409 `AUDIT_NOTE_REFUSAL`; a note of another practice is still 404 first.
`send_request` keeps its own call where the request is created.

Files: `backend/app/services/addenda.py`. Tests: `backend/tests/api/test_audit_provider_guard.py` (compliance's ask
refused with the audit refusal and nothing sent).

## Amended 2026-12-13: dates of service from 1 Oct 2022

A bulk audit of a provider's past charts reaches visits of 2022 to 2024. Uploads refused dates before 1 Oct 2024, and
claims of 2023 and 2024 were not priced.

- **ICD-10-CM FY 2023 and FY 2024.** Vendored with `tools/vendor_icd.py` and `tools/vendor_icd_conventions.py`
  (sources, file names, SHA-256 and counts in [0002](0002-reuse-chartmate.md) and the manifests). FY 2023 is two
  releases: `2023` serves 2022-10-01 to 2023-03-31 and `2023-04`, the April 1, 2023 update, serves 2023-04-01 to
  2023-09-30. The update added 50 codes (Z59.10 to Z59.19, Z91.141, T74.A, Y07.01x among them), turned 7 billable
  codes into headers (Z59.1, Z91.14, Z91.15, Y07.01 to Y07.04) and renamed Z59.87, so one file for the year would
  either refuse Z59.1 on a November 2022 chart or take it on a May 2023 one. The CMS FY 2023 zip is the April version,
  so the October release comes from CDC. An April update is its own release only when it adds codes or changes a
  billable flag; FY 2024's (typographical corrections), FY 2025's and FY 2026's did not, their order files being the
  same codes.
- **Release keys.** A key of `icd.RELEASES` is a fiscal year (`2024`, from the 1 October before) or a mid-year update
  (`2023-04`, from the 1st of that month to the end of the fiscal year). `release_starts`, `release_for` (the latest
  release of the date's fiscal year that has started), `served_from`, `served_through` and `code_set_gap` read the
  keys, so the earliest date of service has one source: the upload refusal, the preview and a failed read now say
  "No code set for dates of service before 1 Oct 2022". `IcdCatalog` looks releases up through `release_for`, the
  claim checks take the conventions of `release_for(date)` instead of the fiscal year, and the defense packet names
  the release (`release_name`: "FY2023 April 1 update (CDC) for the date of service"). The frontend holds no date of
  its own; it shows the server's reason.
- **FY 2024 conventions** are the April 2024 tabular for the whole year. It drops 17 Excludes1 rows the October 2023
  tabular printed (I49 excluding P29.1 and R00.1, J12 excluding J69, J84.9, O29, P23.0, P24 and P35.0, K66.0
  excluding N73.6, O85 excluding O86.1 and O86.2, among them); those pairs are not flagged on visits of October 2023
  to March 2024.
- **Fee schedules 2023 and 2024** (sources in [0081](0081-medicare-2027-changes.md)). `CALENDAR_YEARS` is 2023 to
  2027. 2024 changed its conversion factor on 9 March: `fee_schedule_for` returns `FeeSchedule.on(date)`, RVU24A's
  32.7442 through 8 March and RVU24D's 33.2875 after. Claims to revert grouped notes by year and priced each group on
  1 January, which would have priced every 2024 note at the January factor; `audit_rows.visit_groups` now groups by
  fee period (`priced_on`: 1 January, or the day `fees.conversion_factor_changes()` names within the year) and prices
  each group on that day. 2023 and 2024 claims to revert are priced; before 2023 they are not.
- **Memory.** `tools/catalog_memory.py` loads every release and table the processes use, one at a time, in a bare
  interpreter, and prints the resident memory after each (Linux `/proc/self/status`, Windows working set). Each task
  runs one process (the worker's readers are asyncio loops; the API runs `WEB_CONCURRENCY=1`), so one copy is loaded
  per task. On 2026-12-13, Windows 11 and Python 3.14.7: 27 MB before loading; each ICD-10-CM release 34 MB (the six 204 MB, the three new ones 102 MB); the
  conventions 0.6 to 2.5 MB each (10 MB); each fee schedule 10 to 12 MB (57 MB, the new two 21 MB); the NCCI tables
  55 MB; the HCC model 4 MB; 330 MB in all, 357 MB resident, peak 387 MB. The worker and reader have 2 GB and the API
  1 GB; the API and every worker load the ICD-10-CM catalog at start and the rest on first use. No release costs near
  150 MB, so all stay loaded at start; were the API to run short, a release could be loaded on first use instead.

Not done:

- **E/M before 2023-01-01.** Uploads now take October to December 2022, but hospital, observation, nursing facility,
  home and domiciliary visits were levelled by history, examination and decision making until the 2023 CPT changes.
  The prompts judge every visit by the 2021 office and 2023 other-setting decision making and time, and codes deleted
  on 2023-01-01 (99218 to 99220, 99318, 99324 to 99337, 99343 among them) are not E/M families Bodha levels. A 99310
  audit reaching into the last quarter of 2022 reads those months under the later rules, so its Billed higher and
  Billed lower there are not reliable; Claims to revert does not price them either (no 2022 fee schedule). The owner
  set the earliest date; reading those visits under the 1995 and 1997 rules is its own change.
- **CPT and HCPCS list.** A billed procedure code is checked against the 2026 fee schedule code list
  (`catalog_pfs`), whatever the date: the deleted visit codes above, and 166 codes payable in the 2023 or 2024 fee
  schedule but gone by 2026 (11055 to 11057, 11719 and 11920 to 11922 among them), are shown as "not a 2026 physician
  fee schedule code" for review.
- **NCCI.** The tables serve 2025-10-01 to 2027-03-31. A note of 2022-10 to 2025-09 gets no PTP, add-on or MUE edits
  (`ncci.covers` false, `edits` empty, as for 2025 before), and its diagnosis pointers use the add-on edits kept today.
  Extending needs `tools/fetch_ncci.py --serves-from 2022-10-01` (to keep the PTP and add-on edits deleted since then)
  and the twelve MUE quarters 2022 Q4 to 2025 Q3, which the CMS archive names otherwise than the tool builds (its URLs
  answer 404), so it was left.
- **HCC.** The model is CMS-HCC V28 for payment year 2027. A note of October to December 2022, 2023 or 2024 asks for
  payment year 2023, 2024 or 2025 and its risk summary says not available, as a 2025 note's already did. Those payment
  years used the 2020 CMS-HCC model (V24), alone or blended with V28, so they need the V24 software and the blend of
  each year's rate announcement, not a run of `tools/vendor_hcc.py`.
- **U codes.** Resolved by [0145](0145-upload-audit-hq-and-setup-fixes.md): `is_icd_shaped` and the client's
  `parseCodeList` take the U category, so a billed U07.1 (COVID-19, valid in every release) reads as a code.
- **RVU27A.** CMS has since replaced the zip at the 2027 manifest's URL (4,075,970 bytes, "RELEASED 12/08/2026",
  17,425 codes). The vendored file still matches its manifest; re-vendoring 2027 is its own change.
- **April 1, 2027.** CDC announced 2 new codes from 2027-04-01, and CMS posted the files on 2026-12-04
  ([april-1-2027-code-descriptions-tabular-order.zip](https://www.cms.gov/files/zip/april-1-2027-code-descriptions-tabular-order.zip),
  [april-1-2027-code-tables-tabular-index.zip](https://www.cms.gov/files/zip/april-1-2027-code-tables-tabular-index.zip)).
  Vendor them as `2027-04`, with the October release rebuilt `--serves-through 2027-03-31`, before 2027-04-01.

Files: `tools/vendor_icd.py` (`--serves-through`, mid-year keys), `tools/vendor_pfs_rvu.py`, `tools/catalog_memory.py`,
`backend/app/codes/data/icd10cm_2023.*`, `icd10cm_2023-04.*`, `icd10cm_2024.*`, `icd10cm_conventions_2023.*`,
`icd10cm_conventions_2023-04.*`, `icd10cm_conventions_2024.*`, `pfs_rvu_2023.*`, `pfs_rvu_2024.*`, `codes/icd.py`,
`codes/fees.py`, `services/audit_rows.py`, `claim_checks.py`, `defense_packet.py`.

Tests: `backend/tests/codes/test_icd_releases.py` (the April 2023 split, a 2024 lookup, the gap wording, every release
with its conventions, the older manifests and their integrity), `test_code_libraries.py` (refusal before 2022-10-01),
`test_fees.py` (2023 and both sides of 9 March 2024 by hand from the RVUs, an estimate with G2211, the 2024 manifest),
`tests/services/test_audit_rules.py` (2024 groups priced by period), `test_insight_figures.py` (the unpriced note is
now dated 2022), `tests/api/test_audit_code_sets.py` (upload
refusal at 2022-09-30 and 2022-10-01, Claims to revert for 2023 and 2024 notes read through the API),
`test_audit_reports.py`; frontend fixtures `ProjectProgress.test.tsx`, `projectFolders.test.ts`,
`uploadEdits.test.ts`.

## Amended 2026-12-13 by [0117](0117-engine-fixes-after-review.md)

Dates of service before 1 Jan 2023 are refused at upload, in the preview, at intake and before the model call: "Visit levels before 1 Jan 2023 follow the older E/M rules". October to December 2022 visits are no longer read under the 2023 rules.

## Amended by 0116

Date: 2026-12-13

[0116](0116-project-notes-through-review.md) replaces "Approval and export: never" and "Out of the regular work" above:
a project note now takes its lane, colour group and sampled rounds within its project, and every approval of it
(Approve, Approve together, a round, compliance Confirm and Keep, auto-approval) records an append-only audit verdict
(`audit_verdicts`, migration 0048) and marks the note `audited`; no claim, export or provider request is ever written,
and every guard and trigger above stays. Coders review projects in their queues (`?project=`); starting, uploading,
the report and Visit levels stay with admins and compliance. The report follows the coders' workbook and the audited
levels, HQ spend splits each project from regular work (the gap noted above), and the Compliance copied-text month
report and every intake channel close the items left under Not done. Its review fixes also cover Claims to revert for
unpriced codes, provider days, query figures, HQ's Waiting, templates, the 99310 baseline and margin, patients seen
often and coder imports.

## Amended 2026-12-15

A review of bulk audit found these faults. Each is fixed here.

- **A read without its visit level was audited as Level correct.** Such a note now gets a `review` visit finding,
  "Visit level not read", and goes to a coder. It has no level group and no Bodha level, so it is never Level correct
  or a billed-lower sample, and confirming it needs the billed level kept with a reason. See
  [0124](0124-reading-reliability.md), Amended 2026-12-15.
- **A project of some codes dropped files silently.** The screen and the server left out every file with no billed
  codes, as if it were outside the codes. Now:
  - A file with no billed codes goes in (`audit_projects.may_be_in_scope`). The screen lists it under To check
    without holding the upload back, where the coder can type its code. A file whose billed codes are all outside
    the project's is still left out at upload.
  - The server's `UploadResult.outside_codes` is shown on Upload complete ("Billed outside the project's codes, left
    out: …") before the project opens.
  - The scope is judged again after the read, on the billed codes after any fill from the note
    (`audit_scope.set_aside_outside_codes`, called from `analysis._keep_read` after the findings and rules). A note
    whose codes are all outside is voided by Bodha: no user, reason "billed outside the project's codes", back to
    `ready` when an admin restores it (restoring now places a ready note that has no lane). A note that still has
    no codes stays. Only a note read from the queue is set aside, never one read again while approved, audited or
    exported, and only once: a note an admin restored is kept by every later read.
  - `AuditProjectDetail.outside_codes` counts those notes, and the progress shows "N notes billed outside the
    project's codes, set aside".
- **An audited level in another visit family was always Billed higher.** The outcome now compares the Medicare
  prices of the two codes on the note's fee period and place (`audit_prices.level_price` over a table of every E/M
  price on each price day, so the notes table, the figures and the workbook agree). The audited level is billed
  lower when it pays more, and billed higher when it pays the same or less; Claims to revert counts the latter as
  for any billed-higher note. When either price is unknown (a consultation code, a year without a fee schedule, a
  place in neither setting), the note is billed higher and counted as not priced. For example, on 11 June 2025 at
  place 11, 99306 is 5.42 RVUs × 32.3465 = $175.32 and 99309 is 3.22 × 32.3465 = $104.16. So 99306 confirmed for a
  billed 99309 is billed lower by $71.16, and the reverse is billed higher with $71.16 to revert.
- **Two confirms could race.** `review_actions.note_for(..., locked=True)` takes the note's row lock and reloads it
  in `open_note`, `retry` and `reopen`; `reopen_many` locks its notes in id order and `retry_failed` the notes it
  takes. A second confirm now
  waits, then finds the note audited (409), so one verdict is written. An upload holds the project with a shared
  row lock (`open_project(..., held=True)`), so closing a project waits for uploads in flight and an upload after
  it gets 409.
- **Small leaks.** Search finds audit notes only for `AUDIT_REVIEWERS` (`search._reachable`). The note's project
  line links to the project only for roles that can open it (the audit area or the review area); for others it is
  plain text. A file sent to a project closed during the upload gets 409 `project_closed` (`ProjectClosed`), and the
  screen then says "This project is closed." and turns Start off.

No migration. Code: `backend/app/services/audit_scope.py` (new), `audit_prices.py` (new), `audit_rows.py`,
`audit_projects.py`, `audit_uploads.py`, `audit_views.py`, `analysis.py`, `note_voids.py`, `note_view.py`,
`search.py`, `review_actions.py`, `backend/app/core/errors.py`, `backend/app/api/responses/audits.py`; frontend
`features/upload/projectFolders.ts`, `useProjectUpload.ts`, `useUploadSending.ts`, `components/UploadDone.tsx`,
`ProjectUploadWorkspace.tsx`, `features/audit/components/ProjectFigures.tsx`,
`features/note-review/components/AuditLine.tsx`. Tests: `tests/api/test_audit_code_scope.py`,
`test_audit_other_family.py`, `test_confirm_locks.py`, `test_search.py`, `test_audit_projects.py`,
`tests/services/test_audit_prices.py`, `test_audit_rules.py`; frontend `projectFolders.test.ts`,
`ProjectUploadDone.test.tsx`, `ProjectProgress.test.tsx`, `auditLimits.test.tsx`, `useUploadSending.test.tsx`.
