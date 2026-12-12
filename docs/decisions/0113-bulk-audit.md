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
  a folder of month folders through `webkitdirectory`; each file's folder is its parent folder), so the pipeline is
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
