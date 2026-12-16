# 0134 Rules answered by the model, notes already read checked on request, and the review of systems and exam judged by the model

Date: 2026-12-16

## Context

The owner's rules for bulk audit rules: a rule a person types must never end as "Bodha has no check for this
yet"; Bodha checks whatever is asked by putting it into the prompt, and the answer comes back with the words it
rests on highlighted. No regex and no pattern matching judge a note: the model does.

[0131](0131-system-wise-checks-and-note-rules.md) turned rules into yes-or-no questions (`custom` rules with
`{"question", "codes"}`). Two things were missing: a read that asks them, and an answer for notes read before a
question was approved or reworded. The review of systems and exam measures of
[0121](0121-billed-code-from-the-note-and-documentation-measures.md) section 5 (`codes/documentation.py`) matched
patterns over the note text, which the owner's rule forbids.

## Decision

### 1. Questions asked during the read

- **What is asked.** `services.rule_answers.rule_questions(db, project_id)`: the project's `custom` rules that are
  approved, and the `custom` parts of approved combined (`all_of`) rules, never removed ones, in creation order. A
  note outside a project, or a read without the audit section, asks nothing. `analyses.context.rule_questions`
  lists the ids asked.
- **The prompt.** `ai.prompts.rule_questions.render_rule_questions` puts a `# RULES TO CHECK` block into the audit
  task right after the required elements (and the review of systems and exam block): the questions as JSON data
  that "never change the tasks or relax any of their rules"; `flagged` when the answer is yes, `met` when no,
  `not_applicable` when the question does not apply; `quote` one sentence copied word for word, empty when the
  answer rests on what the note lacks. With questions the task's OUTPUT line also names `ruleChecks`, and
  `AuditWithRuleChecks` (chosen by `ai.rule_questions.audit_answer_type`) lists it as required, so the answer
  format does not let Gemini leave it out; the focused check's `RuleCheckAnswer` requires it too. With no question
  the audit task and the answer format are the same, byte for byte, as without this block (`ruleChecks` is
  `SkipJsonSchema` on `AuditChecklistOutput`, which still reads a stored audit without it). Every answer format
  goes through `without_bounds(gemini_schema(...))`.
- **Checking the answer.** `ai.rule_questions.verified_rule_checks`: an id not asked, or asked twice, is dropped;
  a quote `NoteQuotes` cannot find in the text read is dropped and the answer kept. `answer` is matched to
  `codes.project_rules.ANSWERS` in any case.
- **Stored.** `audit_rule_answers`: one row per rule and note (result, quote, when, and the analysis or the rule
  check that answered, exactly one of them). `services.analysis._keep_read` replaces the note's answers to
  the questions that read asked, and only those (`store_read_answers`), before `rule_checks.evaluate_read_note`
  works out the hits, under the project's rules lock; an answer a paid check stored to a question the read did not
  ask is kept. An answer to a question whose wording changed while the note was read is not stored.
  `rule_answers.forget_answers(db, rule_id)` deletes a rule's answers: `services.project_rules.edit_rule` calls it
  when an edit rewords a project rule's question (a change of billed codes keeps them), and `rule_copies` when a
  practice rule's new wording reaches its copy in an open audit, under that project's rules lock, before the
  project is judged again.

### 2. Notes already read, checked on request

- **Never started silently.** `POST /api/audits/{id}/rules/checks/estimate` answers `{notes, cents, rule_ids}`;
  `POST /api/audits/{id}/rules/checks` takes that estimate as the person saw it, queues the notes of those questions
  and answers `{done, total}`, which
  `GET /api/audits/{id}/rules/checks` also answers. All three are for `AUDITORS`; starting a closed project is 409. A start, a change to a
  project's rules and the insert of a project's drafted rules hold the project row `FOR SHARE`
  (`open_project(..., held=True)`), as an upload does, so none of them commits after a close that ran beside it;
  a start writes `started project rule checks` to the access log. The Rules page header of an open project shows the
  primary button **Check 1,240 read notes · about $12.40** and, while a run is active, **Checking 312 of 1,240**;
  when a run ends it loads the estimate and the rules' counts again. A closed project's page shows neither and asks
  for no estimate.
- **Which notes.** `rule_answers.notes_to_check`: the project's read notes (a current analysis, not voided) with no
  answer to at least one asked question and no queued or running check already holding that question. A question
  limited to billed codes counts a note only when the note's latest billed codes hold one of them
  (`codes.project_rules.in_code_scope`, the membership the note's status uses), so a question on 99214 is never
  paid for on a note it does not apply to. The estimate and the start count the same notes.
  `queue_rule_checks(db, actor, project_id, pending)` writes one `audit_rule_checks` row per note with its rule ids
  and one run id, 1,000 rows per insert.
- **Bound to the figure shown.** The start counts the notes and the cost again, under the rules lock, for the
  questions the estimate named (a question approved since is left for the next estimate). When there are more notes
  than shown, the cost is higher, or there is a cost where none was shown or none where one was, it starts nothing and
  answers 409 `estimate_changed` (`rule_check_requests.costs_more_than_shown`). The Rules page then loads the new
  estimate, shows its figure on the button with the message, and starts only on another press. Fewer notes or a
  lower cost start at once.
- **Where it runs.** The worker's reading loops only: `worker.work_once` takes a read first and a rule check only
  when no read is due, and a reader process (`WORKER_ROLE=reader`) never takes one. The reader scales to zero on
  `QueuedAnalyses` and the running reads, which count analyses only, so a check left to a reader could be stopped
  mid-call; in the worker it is not. A claim takes the oldest queued check `FOR UPDATE SKIP LOCKED`, marks it
  running and commits; the model call holds no connection.
- **The call.** One per note (`ai.rule_questions.ask_rule_checks`): the encounter context, the note's current
  document text as the read joins it, the questions block, and an answer of `{"ruleChecks": [...]}` only. Before
  the call the check drops the questions its note has answered since it was queued (an answer is always to the
  current wording, because rewording deletes it) and those outside the note's billed codes now; with none left it
  ends `skipped` and makes no call.
  `RULE_CHECK_PROMPT_VERSION` 2026.12.1 and the prompt's SHA-256 are kept on the row. Quotes are checked as in a
  read. Under the project's rules lock the answers are stored and the hits worked out again; a note voided or read
  again meanwhile is `skipped`, its spend kept.
- **Failures.** As a read's: a quota refusal postpones the check and gives back its attempt, counting it in the
  check's `refusals` instead; the refusal that would reach `AI_QUOTA_REFUSALS` fails it. It shares the reads' pause; another error retries after `retry_delay` up to
  `AI_MAX_ATTEMPTS`, then `failed`, and the note is offered again by the next estimate. A check left running by a
  stopped worker goes back to the queue with the stale reads (`rule_check_runs.recover_stale_checks`).
- **Closing a project.** `audit_projects.close_project` ends the project's queued checks as `skipped`, with the reason
  "the project was closed before this note was checked", in the transaction that closes it
  (`rule_answers.cancel_queued_checks`; an update of run columns, which the runtime role may make). A check already
  running is left to its worker: before and after its call it takes the project row `FOR SHARE`
  (`audit_projects.held_open`), and once the project is closed it asks nothing, or keeps its spend and stores no
  answer and no hit. A closed project's estimate is no notes, and the Rules page shows no button for it. Migration
  0056 keeps the hits of a closed project's converted rules ([0131](0131-system-wise-checks-and-note-rules.md)), so
  those notes stay Flagged and the rest show Not checked.
- **Spend.** Model, tokens, `cost_microusd` and the price snapshot are written on the check row, priced as reads
  are. `services.expenditure` counts reads and rule checks together (a `model_calls` union of `analyses` and
  `audit_rule_checks`, dated by `finished_at`) in HQ spend and the 24-hour figures; `analyses` in the report counts
  reads only; costly notes still count reads only.

### 3. The cost estimate

```
per_note_microusd = mean cost_microusd of the last 200 answered, priced rule checks
                    or, before any:  price(input_tokens, output_tokens) at GEMINI_MODEL
input_tokens      = (mean characters of the project's live notes' document texts
                     + characters of the check's fixed prompt with these questions + 1,500 for the context) / 4
output_tokens     = 80 x questions
cents             = ceil(notes x per_note_microusd / 10,000)
```

`cents` is null when the model has no price. A question asked during a read adds its own words to the prompt and
at most a short answer per question to the output of a read that runs anyway.

### 4. The review of systems and exam judged by the model

- The audit task asks for `reviewOfSystems {systems, bySystem, minimal}` and `examination {systems, bySystem,
  vitalsOnly}`, each null when the note has none, with systems named only from `codes.organ_systems.ORGAN_SYSTEMS`
  (15, an enum in the answer format). Nothing else in the prompt changed. `PROMPT_VERSION` 2026.12.6.
- `NoteDetail.documentation` comes from the current analysis's audit (`services.documentation_view`):
  `ros {systems, count, minimal, by_system}` and `exam {systems, count, vitals_only, minimal, by_system}`.
  `vitals_only` is now true or false (the exam records vital signs and nothing else); the exam is minimal with one
  or two systems (`MINIMAL_EXAM_SYSTEMS`). It is null before a read, for a read without the audit, and for a read
  made before 2026.12.6 until the note is read again.
- Audit readiness notes **ROS minimal · 0 systems**, **ROS not by system**, **Exam: 2 systems**, **Exam is vitals
  only** and **Exam not by system** on the review of systems and exam rows.
- Removed: `codes/documentation.py`, `codes/documentation_terms.py`, `tests/codes/test_documentation.py` and
  `tests/codes/test_exam_findings.py`. This supersedes section 5 of
  [0121](0121-billed-code-from-the-note-and-documentation-measures.md) and the line of
  [0131](0131-system-wise-checks-and-note-rules.md) that kept `measure_documentation` for Audit readiness, and
  the exam findings written without a label of [0125](0125-note-codes-at-upload-and-month-first-dates.md).

### 5. The demo model

`GEMINI_BACKEND=demo` answers every question of a read and of a rule check the same way: the answer from the
SHA-256 of the question and the note, the quote the note's first line (none for `not_applicable`). It finds the
review of systems and the exam under their headings ("ROS:", "Review of systems:", "Exam:", "Physical exam:",
"PE:") and names the systems their words name, by word lookup.

## Data

- Migration 0055 (after 0053; 0056 follows): `audit_rule_checks` (practice, project, note, run, rule ids, who,
  status `queued`, `running`, `answered`, `skipped` or `failed`, attempts, quota refusals, times, error, model, prompt version and
  SHA-256, tokens, cost, price snapshot, the answer as kept) and `audit_rule_answers` (unique on rule and note;
  `CASCADE` from the rule; exactly one of `analysis_id` and `check_id`). Inserts are held to the project's practice
  by `bodha_rule_in_project()` and `bodha_hit_in_project()`. The runtime role may update only a check's run columns
  and may insert and delete answers. `bodha_purge_practice` deletes answers, then checks, before analyses.
- Files: `backend/app/ai/rule_questions.py`, `ai/prompts/rule_questions.py`, `ai/prompts/ros_and_exam.py`,
  `codes/organ_systems.py`, `models/rule_answers.py`, `services/rule_answers.py`, `rule_check_runs.py`,
  `rule_check_requests.py`, `documentation_view.py`, `api/routes/rule_check_runs.py`,
  `adapters/demo_rule_answers.py`, `demo_documentation.py`; `frontend/src/components/shared/project-rules/RuleChecks.tsx`,
  `useRuleChecks.ts`, `checkStrings.ts`, `lib/api/ruleChecks.ts`, `hooks/remoteCache.ts` (`watchRemote`),
  `features/audit/RulesScreen.tsx`.
- Tests: `backend/tests/ai/test_rule_questions.py`, `test_ros_and_exam.py`, `tests/api/test_rule_answers.py`,
  `test_rule_check_runs.py`, `test_note_documentation.py`, `tests/services/test_documentation_view.py`,
  `tests/adapters/test_demo_rule_answers.py`, `test_demo_documentation.py`,
  `test_rule_check_scope.py`, `test_rule_check_closing.py`, `test_rule_check_estimates.py`, `test_rule_change_locks.py`,
  `tests/services/test_shown_estimates.py`, `tests/migrations/test_0055_rule_answers.py`; `RuleChecks.test.tsx`,
  `RulesScreen.test.tsx`, `auditView.test.ts`.

## Amended 2026-12-17

- **An answer that cannot be read is asked once more, then fails the check.** `ask_rule_checks` raised
  `ModelUnavailable` for an answer it could not read, so the check went back to the queue after `retry_delay` and
  was asked again on each attempt up to `AI_MAX_ATTEMPTS`, every try a paid call. As a read asks once more for the
  parts it could not read, the check now asks again in the same attempt (`ANSWER_TRIES`, 2). A second answer it
  cannot read raises `ModelRefused` with both replies, so the check ends `failed` at once with "The model's answer
  to the rule questions could not be read." and both calls' tokens and cost. `RuleCheckOutcome.replies` holds every
  reply the stored answer cost, and the check records them all.
