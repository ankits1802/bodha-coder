# 0116 Bulk audit notes go through the regular review and end in an audit verdict, never a claim

Date: 2026-12-13

## Context

On the 12 December call the physician described how an audit should run (00:41–00:43): "A coder would have to
review a certain bunch, that flow remains the same… we are putting it in and then the logic of a certain percentage
of level correct gets checked, the upcoded comes in, the downcoded comes in, that algorithm, the flowchart process
remains the same… if I upload 50 charts that flow would be activated… all that could be tested well with this
project." The same call said project notes are dumped and reported, never sent back to the provider for addenda. The
owner confirmed: project notes go through the regular review flow. Under [0113](0113-bulk-audit.md) an audit note took
no lane, was never sampled and could not be approved, so nothing of the review flow could be exercised on a project.

## Choice

- **Lanes and rounds within the project.** `placement.refresh_placement` places a project note with `routing.place`
  as any note: billed higher or lower and other changes in the coder lane, level correct in the approve lane,
  compliance for a flag, a critical audit risk or a drop of two levels, and the same colour groups and `sampleable`.
  Two differences: it never waits on the provider (a request is never consulted), and a placement in the provider lane
  (questions to send) becomes the approve lane's `matches` (`routing.without_provider`), since nothing is ever sent.
  `review_rounds.project_id` scopes a round: drawing, waiting counts, the open round and the last ended round take
  `in_scope(project_id)` and `round_members.round_scope(project_id)`, one open round per practice, project and group
  (`uq_review_rounds_open_scope`, `NULLS NOT DISTINCT`). A project's round never takes regular notes and the regular
  round never takes project notes. The practice's sample percentages and pass mark apply. Today's samples to check,
  Insights' round agreement and the daily 07:00 draw stay with regular work; a project's round is drawn from the
  project (an explicit action), its samples assigned to the practice's coders as any round's are.
- **The audit verdict.** `services/audit_verdicts.record_verdict` is the one writer: an append-only
  `audit_verdicts` row (note, project, reading, the audited claim's codes, its E/M code as `visit_code`, every
  decision on the note as the approval snapshot records them, including a kept level with its reason, the reason,
  the round, who, when) and the note becomes `audited` (a new status), headline Audited, out of every lane. Every
  approval path reaches it: `approval._signed_approval` (single Approve, each note of Approve together, each note of a
  round approval, compliance Confirm and Keep) branches on `is_audit_note` after the same readiness checks and
  signature as a claim, and `auto_approval._approve_automatically` records reason `auto` with no person. No final code
  set, approved claim, seal, export line or provider request is ever written for a project note; the database trigger
  of 0047 stays and a second trigger refuses a verdict for a note that is not in the verdict's project. Reasons:
  `approved`, `round`, `compliance confirm`, `compliance keep`, `auto` (a person is required unless `auto`).
- **A billed-lower round in a project audits at Bodha's level.** A regular billed-lower round approves at the billed
  codes unless the practice asks providers to approve raises; in a project nothing is billed and nobody is asked, so
  "Bodha is right" means Bodha's level is the audited level: the round accepts the higher level for each note.
- **Reopen.** `review_actions.reopen_note` takes `audited` as it takes `approved`; the note goes back to its lane and
  the verdict rows stay. Only a note still `audited` counts its latest verdict (`audit_verdicts.audited_level`,
  `current_verdict`), so a reopened note reads "not yet audited" until it is confirmed again.
- **Never the provider.** Every guard of [0113](0113-bulk-audit.md) stays. In note review Ask for addendum and Ask
  again stay hidden and refused, the provider-step line is never shown, and Approve reads **Confirm audit level
  99309** (the primary); compliance's Confirm reads the same. Flag for compliance is offered, since compliance review
  is part of the regular flow and reaches nobody outside the practice.
- **Review queue scoped to a project.** `GET /api/notes?project_id=`, `GET /api/rounds/{group}?project_id=`,
  `POST /api/rounds {project_id}` and `POST /api/notes/retry {project_id}` scope the queue, its counts, rounds and Read N
  again to one project (`audit_projects.project_to_review`: admins, coders and compliance, `core.roles.AUDIT_REVIEWERS`;
  404 for another practice's project). Without it everything stays regular work. The screen keeps the project in the
  address (`/queue?project=`), in every note link, in note review's next and previous and back link, and in the round
  panel's links; the queue's header names the project as a link and the primary reads Confirm N audit levels; saved
  views are not offered there. `GET /api/audits/{id}/review` gives a project's lanes, groups, failures, audited count
  and each sampled group's round, shown on the project page as Review entry points.
- **Coders in the area.** Coders now open Bulk audit (frontend area `auditReview`): the projects list and, for each
  project, its Review entry points. Starting, uploading, closing, importing coder levels, the report, the notes
  table and Visit levels stay with admins and compliance (`AUDITORS`, area `audit`).
- **Assignment.** Automatic assignment takes project notes when the practice's setting is on, choosing the coder with
  the fewest open notes of the same project (`in_scope(note.project_id)`); assigning by hand works in the project's
  queue as anywhere.
- **The report in the coders' workbook.** Each note's outcome is computed in SQL from the audited level where a
  verdict exists, else Bodha's level group (`audit_rows._outcome_of`, E/M family and rank from `codes.em`), and so are
  the figures (`AuditFigures.audited`), the outcome filter, and Claims to revert (billed against the audited level,
  else Bodha's). The CSV's note rows are Date of service, Patient, Table A, Table B, Table C ("Required component
  present", "Required component absent", "Not required", from the visit finding's `levels[].component`), CPT coded,
  Status (Level correct, Billed higher, Billed lower, Missing modifier: a level-correct note whose reading adds a
  modifier; Not read; Visit level not confirmed), Audited level (the verdict's code, else "99308 (not yet audited)"),
  Bodha level, Coder level, Difference (USD), Comments (the visit finding's `recommendation`), Specific comments (the
  `checklist` as "item – Yes" or "item – Not mentioned", joined by "; ") and Note id; the summary adds
  `notes_audited` and `level_correct_percent`. The project page's notes table adds Status and Audited level, and its
  details add each table's required component, Comments and Specific comments; a stat Audited joins the figures.
- **Spend by project.** HQ spend groups reads by practice, provider and project (`SpendRow.project_id`, `project_name`);
  a practice's report adds `work` (regular work first, then each project by cost: reads, notes, cost), shown on the
  HQ practice's Spend tab as Spend by work. This closes the gap 0113 left.

## Fixes of the earlier review

- The Compliance copied-text month report, its outside-AI list and a pattern's notes ignore audit notes
  (`outside_audits()` in `copied_text_report._patterns`, `_cluster_rows` and `outside_ai_report.outside_ai_notes`).
- A date of service no code set covers is refused at intake on every channel, before a note is stored:
  `uploads._check_plan` (every person's and intake upload) refuses it, the watched folder rejects the file with the
  reason (`intake._placement_problem`), email intake refuses that file only (`email_intake_files.plan_for`) and the EHR
  pull records `no_code_set` (a new `ehr_documents.reason`).
- Claims to revert never counts an unpriced code as $0: `estimates.estimate_difference` is None ("not priced") when the
  two sides' unpriced lines differ (the consultation codes 99242 to 99255 are status I), so 99245 against 99244 is not
  priced, nor 99223 against 99254.
- Audit notes no longer reach regular work: a note's provider day compares only notes of its scope and Flagged days
  takes regular work (`day_checks`), queries per 100 notes (`query_metrics`) and HQ's Waiting count regular notes, and a
  passage becomes a template only when three providers share it within one scope (`passage_index._mark_templates`).
- The 99310 share needs a practice baseline of ten visits too (otherwise **No practice baseline**, `no_baseline`), the
  five-point margin is compared in integer tenths of a percent so exactly five points is In range, and patients seen
  often place dated visits first and join an undated visit to the one dated patient of that name (never to two), so
  two same-name patients with different birth dates are never merged. Coder imports prefer a coder code column over a
  plain code column, and two rows for one note both count as matched (the later code kept).
- The project upload: on `/audit/new` (no project yet) a file regular work holds is no longer marked already uploaded,
  so it is sent ([0113](0113-bulk-audit.md) scopes "already uploaded" by project); "Create and read" creates the
  project once however often it is pressed (`useNewProject` keeps the creation in flight, the start is pending and
  guarded) and the form locks once the project is being created; a note whose page one could not be read counts as
  in a code-limited project until its codes are typed; changing the provider keeps the chosen files; the left-out
  rows (already uploaded, duplicate copies, same visit, No code set, too large or unreadable) are listed under To check
  with the regular upload's actions and a folder's non-note files are named (`SkippedFiles`); folders are named by
  their path below the chosen folder ("2025/12"), so two years' December folders never merge.
- The project page refreshes every five seconds while notes are read; the share card says its standing in words;
  headings follow the page (the failures row is an h2, the patients under a flag an h4, under Insights an h3); Visit
  levels shows either the empty state or the list; a coder's link from note review opens the project's queue; names
  and dates of the projects table and notes table stay on one line; unused strings and helpers are gone; the flag card
  is built from `Disclosure`; a patient seen often in two months counts once.

## Follows

- **Migration 0048** (after 0047): creates `audit_verdicts` with `bodha_append_only`, `bodha_stamp`,
  `bodha_no_truncate` and the scope guard `bodha_verdict_in_project` (trigger `bodha_verdict_scope`), grants
  `SELECT, INSERT`, adds its purge step before `review_round_notes`, adds `review_rounds.project_id` with its key
  `NOT VALID`, and widens `ck_notes_status_allowed` (`audited`) and `ck_ehr_documents_reason_allowed` (`no_code_set`)
  `NOT VALID`, in one transaction under a 30-second lock timeout; then, each on its own outside a transaction, validates
  the key and both checks, builds `uq_review_rounds_open_scope` `CONCURRENTLY` (dropping an invalid one first) and drops
  `uq_review_rounds_open_group` `CONCURRENTLY`. A run again after a failure skips the committed part. The downgrade
  refuses while a verdict, an audited note, a project round or a `no_code_set` refusal exists.
- API: `/api/audits/{id}/review`; `project_id` on `GET /api/notes`, `GET /api/rounds/{group}`, `POST /api/rounds` and
  `POST /api/notes/retry`; `QueuePage.project`, `GroupRound.project_id`, `NoteProject.verdict`, `AuditNote.outcome`,
  `audited`, `audited_level`, `WhyLevel.component`, `VisitWhy.recommendation` and `checklist`, `AuditFigures.audited`,
  `PracticeSpend.work`; note status `audited`; EHR reason `no_code_set`; share standing `no_baseline`.
- Amends [0113](0113-bulk-audit.md) (lanes, rounds, approval as a verdict, coders review, the report),
  [0088](0088-colour-groups-sampling-and-provider-level-steps.md) (a round belongs to regular work or one project),
  [0101](0101-large-uploads.md) (audit notes are reviewed in their project's queue, never the Review queue) and
  [0114](0114-note-size-assignment-and-cost-alert.md) (audit notes are assigned automatically, counting the open notes
  of their own project).
- Not done: a project's rounds are not drawn daily on their own; an auditor draws them. A note audited and then
  reopened keeps its verdict rows; the report counts only notes still audited.

## Files

`backend/alembic/versions/0048_audit_verdicts.py`, `app/models/quality.py` (`AuditVerdict`), `models/review_rounds.py`,
`models/tables.py` (`AUDITED`), `models/ehr.py`, `core/roles.py` (`AUDIT_REVIEWERS`); `app/services/audit_verdicts.py`,
`audit_review.py`, `audit_workbook.py`, `approval.py`, `auto_approval.py`, `placement.py`, `routing.py`,
`review_rounds.py`, `round_members.py`, `round_approval.py`, `daily_rounds.py`, `round_agreement.py`, `worklists.py`,
`auto_assignment.py`, `review_actions.py`, `audit_projects.py`, `audit_views.py`, `audit_rows.py`, `audit_reports.py`,
`audit_notes.py`, `claim_snapshots.py`, `note_view.py`, `same_visits.py`, `scanned_pages.py`, `expenditure.py`,
`copied_text_report.py`, `outside_ai_report.py`, `uploads.py`, `intake.py`, `email_intake_files.py`,
`ehr_documents.py`, `estimates.py`, `day_checks.py`, `query_metrics.py`, `hq.py`, `passage_index.py`,
`visit_patterns.py`, `coder_levels.py`; `app/api/routes/audits.py`, `rounds.py`, `work.py`, `notes.py`, `bodies.py`,
`responses/audits.py`, `notes.py`, `rounds.py`, `work.py`, `expenditure.py`. `frontend/src/features/queue`
(`QueueScreen`, `QueueHeaderActions`, `RoundPanel`, `BulkBar`, `BulkActions`, `QueueRowView`, `queueRules`,
`useQueueFilters`, `useQueueActions`, strings), `features/note-review` (`permissions`, `providerStep`, `ClaimActions`,
`StatusBanner`, `AuditLine`, `ReviewDialogs`, `NoteReviewScreen`, `useNoteData`, `useReviewNavigation`, strings),
`features/audit` (`ProjectScreen`, `ProjectsScreen`, `ProjectReview`, `AuditNoteRow`, `WhyBreakdown`, `ProjectNotes`,
`ProjectFigures`, `ProjectFlags`, `FlagCard`, `ProjectsTable`, `auditFacts`, `useWhileReading`, strings),
`features/upload` (`useNewProject`, `NewProjectScreen`, `ProjectForm`, `ProjectUploadWorkspace`, `UploadBar`,
`UploadWorkspace`, `SkippedFiles`, `projectFolders`, `useProjectUpload`, `useUploadEntries`),
`features/hq/spend/WorkSpendTable`, `features/hq/practice/SpendTab`, `features/insights`, `features/setup/ehr`,
`components/shared` (`noteStatus`, `visit-patterns`, sidebar, tour, strings), `lib/roles.ts`, `lib/paths.ts`,
`lib/api` (`audits`, `rounds`, `notes`, `types`).

## Tests

`backend/tests/api/test_audit_claim_guard.py` (placed in its lane and out of the regular queue; a verdict and no
claim for Approve, Approve together, a lower level with the provider step on, a kept level with its reason, compliance
Confirm and Keep, auto-approval; reopen; the scope trigger; the writer refusing a regular note; never billed),
`test_audit_review.py` (a project's round holds only its notes and the regular one none; a round approval records
round verdicts; a billed-lower round audits at Bodha's level and asks nobody; a coder reviews, other roles and
practices refused; the review counts; Read N again within the project), `test_audit_reports.py` (the workbook columns
and summary; the audited level changing the status, the figures and the outcome filter), `test_audit_projects.py`
(coders list and review, never manage), `test_auto_assignment.py`, `test_expenditure.py` (spend by work),
`test_audit_scope.py` (copied-text report, provider day, HQ waiting and query figures, templates within a scope),
`test_intake.py`, `test_email_intake.py`, `test_ehr_pull.py` (no code set at intake),
`backend/tests/services/test_audit_rules.py` (audited figures, unpriced consultations, workbook row and texts, coder
code column, two rows for one note), `test_visit_patterns.py` (baseline, five points, undated visits),
`backend/tests/migrations/test_0048_audit_verdicts.py`; `frontend/src/features/queue/__tests__/ProjectQueue.test.tsx`,
`RoundPanel.test.tsx`, `features/note-review/__tests__/auditLimits.test.tsx`,
`features/audit/__tests__/ProjectReview.test.tsx`, `AuditNoteRow.test.tsx`, `ProjectsScreen.test.tsx`,
`ProjectFlags.test.tsx`, `useWhileReading.test.tsx`, `auditFacts.test.ts`,
`features/hq/practice/__tests__/SpendTab.test.tsx`, `features/upload/__tests__/useUploadEntries.test.tsx`
(a new project's files regular work holds are sent, the provider change keeps the files),
`projectStart.test.tsx` and `ProjectUploadWorkspace.test.tsx` (one project however often Create is pressed, the form
locked, skipped files named), `projectFolders.test.ts` (unread notes in scope, folders by path); the journey `frontend/e2e/journeys/bulk-audit.spec.ts` (create a
project, upload, check and confirm the level-correct sample, a coder confirms the billed-higher note, the report shows
the audited levels) with the `audit-day` seed adding a coder and signatures.

## Amended 2026-12-13: files refused while sending

When the server refuses a file while a project upload sends it (New project or Upload more), the screen no longer
opens the project: `useUploadSending` returns the run's refused files on its outcome, and `ProjectUploadWorkspace`
shows the regular upload's `UploadDone` with the notes being read, each refused file and its reason, and Open project
as the only button; with nothing refused the project opens as before. Files left out before sending (too large, or
refused on page one) do not hold the screen, since To check already lists them. Test:
`frontend/src/features/upload/__tests__/ProjectUploadDone.test.tsx`.
