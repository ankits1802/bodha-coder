# 0130 Practice rules, copied into each bulk audit and unchecked per audit

Date: 2026-12-16

Context: project rules ([0123](0123-google-drive-and-project-rules.md)) belong to one bulk audit, so a practice that
looks for the same things in every audit has to say them again each time. Dr A K asked for rules at two levels: a
practice-wide list, drafted the same way, that every bulk audit starts with, and a choice in each audit to leave one
of them out. This record changes 0123 where it says what a project's rules are; 0123 stays current for the rest.

## Choice: practice rules

- **Their own table.** `audit_practice_rules` has the columns of a project rule without the project: practice, draft,
  kind, settings (`params`), the sentence it came from, `proposed`, `approved` or `removed`, and who made, approved,
  edited and removed it and when. Never deleted; the kind, the sentence, the draft and who made it are written once.
  Rejected: project rules with a null project (every project query and the hits table would have to tell the two
  apart, and the scope triggers of 0051 would lose their meaning).
- **Drafted like a project's rules.** `POST /api/practice/rules/draft {text}` runs the same model call, limits,
  ledger and two-minute repeat as a project draft (`rule_drafts.DraftScope`). Its ledger row in `audit_rule_drafts`
  has `project_id` null, keeps tokens, cost and price snapshot, and is counted wherever drafts are counted. A practice
  has no billed codes of its own, so the model is given none as context; the codes a question names are checked
  against the catalogue, as in a project.
- **Questions and missing elements only.** Drafting proposes a yes or no question (`custom`, limited to billed codes
  or not) or a missing required element (`required_element_absent`), as in a project
  ([0131](0131-system-wise-checks-and-note-rules.md)). A practice rule is never a combination, so nothing at the
  practice level joins, remaps or refuses parts.
- **Approved, edited and removed like a project's rules**: editing returns a rule to proposed. The shared steps live
  in `services.rule_lifecycle`; the project and the practice each find their own rule and lock their own scope.
- **Who.** Reading the list (`GET /api/practice/rules`) is for `AUDITORS`, as a project's rules are; drafting,
  approving, editing and removing are for the roles that change practice setup (`ADMINS`). The web shows them in
  Settings, Setup, under the new section **Rules**.

## Choice: copies in each project

- **A copy is a project rule.** Each practice rule in force in a project is an `audit_project_rules` row with
  `practice_rule_id` set, unique per `(project_id, practice_rule_id)`. The copy has the practice rule's draft, kind,
  sentence and settings, so everything that reads a project's rules (hits, flags, the notes filter, the report) works
  on it unchanged. A trigger refuses a copy whose practice rule is of another practice or another draft.
- **When.** Creating a project copies every approved practice rule into it, approved, before the project is
  committed. Approving a practice rule copies it into every open project; editing or removing it changes or removes
  its copies in open projects. Closed projects never change. One idempotent step, `rule_copies`, mirrors a practice
  rule into a project: the copy's status follows the practice rule's (approved, proposed after an edit, removed), and
  its settings follow too. A practice rule that was never approved is never copied.
- **Settings as they are.** A copy's settings are the practice rule's, whatever the kind, so a new kind needs no
  change here.
- **Locks.** A practice change takes `practice-rules:<practice id>` (a transaction advisory lock) before it reads
  its rule, then holds each open project `FOR SHARE` and its copies `FOR UPDATE`. Creating a project takes the same
  lock after inserting the project and before copying, so a project being created and a practice change never miss
  each other. Nothing takes the two locks in the other order.

## Choice: checking and unchecking in a project

- **Unchecking is a status.** `POST /api/audits/{id}/rules/{rule}/exclude` sets a copy to `excluded` and records
  `excluded_by` and `excluded_at`; `…/include` sets it back to approved with the person who checked it. The project's
  rule checks count only status `approved` as in force (`rule_checks.specs_of`), so an excluded rule produces no hits,
  no flag card and no filter, with no change to them. Rejected: a separate boolean beside `approved` (every query that
  means "in force" would have to learn it, and `rule_checks` is not changed by this work).
- **The choice outlives practice changes.** `excluded_at` is the project's choice. A practice edit sets the copy to
  proposed with the edit; when the practice approves it again, a copy with `excluded_at` comes back `excluded`, not
  approved. Removing the practice rule removes the copy either way.
- **Only a practice rule in force can be chosen.** Checking or unchecking a project's own rule answers 409 ("only a
  practice rule can be checked or unchecked for one audit"), and so does a copy the practice has not approved (409,
  "approve it in Setup first").
- **A copy is changed in Setup only.** Approving, editing or removing a copy in a project answers 409 ("this rule
  comes from the practice's rules; change it in Setup, or uncheck it for this audit"). A combined rule a project
  already has from before 0131 joins only the project's own rules, so a copy is never a part.
- Each choice judges the project's notes again in the request, as a project rule change does (0123).

## Choice: judging open projects again in the background

- A practice change can touch every open project, so the request does not judge them. It writes one row per changed
  project to `audit_rule_jobs` (practice, project, when), in the same transaction as the copies.
- The worker's shared job **project rule re-checks** (every 15 seconds, at most 120 seconds a run, in the shared job
  slots) runs in one worker at a time under `exclusive_job` ("project rule re-checks"). It takes the project of the
  oldest row and that project's rows, runs `rule_checks.reevaluate_project` (which takes the project's rules lock),
  deletes only the rows it took and commits, one project per transaction. A change committed while it ran leaves its
  own row, so the project is judged again. A project that fails is logged and skipped for the rest of that run and
  tried again on the next one. Rejected: claiming rows `FOR UPDATE SKIP LOCKED`, which needs an `UPDATE` grant on a
  table the runtime role should only insert into and delete from.
- A project is **pending** while a row for it exists: `ProjectRules.pending` is true, the rules panel's header and
  the project page say "Updating rule results", and both reload every 5 seconds until it is false. The practice list
  is pending while any of its projects is.
- Changes to one project (its own rules, checking and unchecking) still judge it in the request.

## Choice: what the copy leaves to the model checks

A question is answered by the model as it reads a note ([0131](0131-system-wise-checks-and-note-rules.md)). This
work never calls the model: the background job runs `reevaluate_project`, which judges the answers already stored
and asks nothing. A question copied into an open project is not asked of the notes the project has already read; it
shows "Not checked" on them until they are answered. `rule_copies.sync_open_projects` returns, for each open project
it changed, the copies that came into force (`CopyChanges.in_force`). Asking those notes is the paid job
`rule_check_requests.start_checks(db, actor, project_id, shown, *, prices, model)`, started only by the person's click once the cost
is shown; nothing here starts it.

## What follows

- Migration 0052 ([OPERATIONS](../OPERATIONS.md#migration-0052-practice-rules)); its `down_revision` is 0051.
- `openapi.json` and `frontend/src/lib/api/schema.ts` are generated; regenerate them after merging with other API
  changes.
- Exclusion depends on `rule_checks` treating status `approved`, and nothing else, as in force. If that changes,
  `excluded` must be revisited with it.
- 0052 and 0056 ship together, so no practice rule has a kind 0056 retires. 0056 converts project rules only; if
  0052 were released alone, its practice rules would need the same conversion.
- HQ Spend and Costly notes still read analyses only, so practice drafts, like project drafts, are in
  `audit_rule_drafts` but not in those figures (0123).

Amendment (2026-12-17): a practice change writes its access-log line after it has mirrored the rule into every open project, so after every project rules lock a reworded question takes. It wrote it first, and the flush before the copies were read took the practice's access-log chain lock, while a read takes a project's rules lock before it writes the access log: rewording a practice rule during a bulk audit read could deadlock.
