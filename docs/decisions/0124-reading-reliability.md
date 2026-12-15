# 0124 Reading reliability: longer Gemini calls tried once more on a timeout, an answer format Gemini accepts, and quicker bulk audit pages

Date: 2026-12-14

## Context

Production checks on 13 and 14 December found two faults in reading:

- **Timeouts.** One note failed after all 9 of its Gemini calls (3 calls in each of 3 attempts) ended in
  "Gemini generate_content failed after retries (TimeoutError)", and Read again failed the same way. Each call was
  cut at 90 s (`GEMINI_TIMEOUT_SECONDS`) and tried three times, and a read was cut at 600 s
  (`AI_JOB_TIMEOUT_SECONDS`). The note has no stored text, so Gemini also transcribes the PDF in the same call.
  Another note was read only on its third attempt, after 242 s. CPU, the database, the quota and the queue were
  ruled out. `analysis_failures` held 9 rows in 7 days, all TimeoutError, and the gold-set run lost 4 cases the
  same way.
- **The first call of every read refused.** Since about 5 December Gemini has answered the first, structured
  call of every read with HTTP 400 (453 times on 13 December). The adapter then sent the call again without the
  response schema and the read went on unconstrained. Gemini's message was not logged. Reads on 28 November were
  fine.
- **Slow bulk audit pages.** `GET /api/audits/{id}/notes` took 3 to 24 s and `GET /api/audits/{id}` up to 7.8 s,
  slowing cheap routes beside them (`/api/notes` 2.6 s). The notes query ran twice for each page.

## Choice

### 1. Timeouts

| Setting | Before | Now |
|---|---|---|
| `GEMINI_TIMEOUT_SECONDS`, one Gemini call | 90 s | 180 s |
| Tries of a call that timed out | 3 | 2 (`gemini_failures.TIMEOUT_RETRIES` = 1) |
| Tries of a call with another transient error (429, 5xx, 408, 409, 425, connection) | 3 | 3 |
| `AI_JOB_TIMEOUT_SECONDS`, one read | 600 s | 1200 s |
| `AI_MAX_ATTEMPTS`, reads before the note fails | 3 | 3 |

- `adapters/gemini_failures.retry_operation` counts timeouts (`is_timeout`: the `TimeoutError` our own
  `asyncio.timeout` raises) apart from the other retries: a second timeout ends the call, a timeout followed by a
  503 still gets its third try. A Gemini-side `DeadlineExceeded` or HTTP 504 is a transient error like any other 5xx
  and keeps three tries: it comes back from Gemini, not from our clock.
- The SDK sets no HTTP timeout and no retries of its own by default (`google-genai` 3.6.1, `HttpOptions.timeout`
  and `retry_options` unset), so the adapter's 180 s bound and its tries are the only ones on a call. Evaluation
  runs have no read limit of their own; their calls take the same per-call bound and tries.
- **The budget.** A read makes the bundled call and at most one top-up. A call that times out twice takes
  2 × 180 s plus at most 1 s of backoff = 361 s, so both calls take at most 722 s, inside the 1200 s read limit with
  478 s for the PDF, the note text and the database. A test holds the defaults to this
  (`tests/ai/test_gemini_failures.py`). Within one call the worst case is a structured call that ends in three
  slow 500s, then the call without the schema timing out twice: about 3 × 180 + 3 + 361 = 904 s. The read limit then
  cuts the read and it is tried again as its next attempt, like any read cut off.
- A note whose every call times out fails after 3 attempts of 361 s with 30 s and 2 minutes between them: about
  1,233 s, 21 minutes. Stale-read recovery waits twice the read limit, now 40 minutes.
- The values live in `core/config.py` only. The task definitions in `infra/tofu` set neither variable, so nothing
  needs applying; raising them later means adding both to `reading_environment` in
  `infra/tofu/modules/app/tasks.tf`.
- **Read again.** `review_actions.retry` and `retry_failed` add a new analysis (`request_analysis`: the next
  revision, `attempts` 0, queued), and the worker reads the limits from its settings at each claim, so Read again
  on a failed note starts a new read with every attempt and the current limits. No code change;
  `tests/api/test_failed_reads.py` checks it.

### 2. The 400: an empty enum value in the answer format

- **Cause, found without a live call.** Commit a6019c00 (4 December, merged 5 December; decision
  [0078](0078-evidence-locked-visit-levels.md)) gave `RiskEvidence.decision` the enum
  `["", "start", "stop", "change", "continue"]`. Google's structured output reference says enum values must be
  non-empty strings: "Including an empty string (`""`) returns a `400 INVALID_ARGUMENT` error (`cannot be empty`)"
  (<https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/control-generated-output>, Supported
  schema fields). Every read includes the E/M part, so every first call carried it.
- **Evidence.** The call without the schema succeeds with the same model, contents and settings, so only the
  schema differs. Between 28 November and 5 December the schema is the only input that changed: the
  `google-genai` pin (3.6.1) has not moved since 26 November and the adapter changed only on 28 November. The
  schema before a6019c00 had no empty enum value (14.9k characters, 140 properties, 40 enum values, nesting 5); the
  one after has one (16.9k characters, 156 properties, 64 enum values, nesting 5). Decision
  [0108](0108-meat-by-element.md) (MEAT, 9 December) came after the refusals began.
- **Caveats.** The rule is written on the Vertex AI page; the Gemini Developer API page, which production uses
  (<https://ai.google.dev/gemini-api/docs/structured-output>), names no such rule and says only that schemas over
  its complexity limits are refused with `400 INVALID_ARGUMENT`. Complexity, which also grew in a6019c00, is the
  second explanation. The new log line settles it on the first reads after release.
- **Fix.** `decision` is now `{"anyOf": [{"type": "string", "enum": ["start", "stop", "change", "continue"]},
  {"type": "null"}]}`, with no default in the schema (so no default outside the enum is sent). The prompt still
  asks for `""` for an item that is not a drug; under the schema the model answers null or leaves the key out, and
  `RiskEvidence` reads null, a missing key and `""` alike as no decision. The Python type stays `str`, so stored
  reports and unconstrained answers read as before. The prompt and `PROMPT_VERSION` are unchanged.
- **The rule is tested.** `tests/ai/test_answer_format_limits.py` walks the whole answer format
  (`bundle_schema` of every part) and fails on an empty or non-string enum value or an empty property name, the
  two rules Google documents as a 400.
- **Logged.** When the structured call is refused (400, or 500 after retries) the adapter logs
  `Gemini schema-constrained call failed (HTTP 400 INVALID_ARGUMENT: <Gemini's message>); retrying once without
  the schema` (logger `app.adapters.gemini`, warning; `gemini_failures.refusal_text`): the HTTP code, Gemini's
  status and its message on one line, at most 1,000 characters, never the prompt, the note or the error's details.
  The message stays out of the error text, because that text becomes `analyses.error` and the Failed list.
- **What follows.** Reads since about 5 December ran without structured output; with this release they run with
  it again. Compare gold-set runs across the release with that in mind.

### 3. Bulk audit pages: each per-note lookup once, and one statement a page

- **Likely cause, read from the query, not from a plan.** `audit_rows` (decisions [0113](0113-bulk-audit.md), [0116](0116-project-notes-through-review.md))
  selects each note's levels with correlated sub-selects (the latest verdict, the first E/M code of the latest
  uploaded billed codes, the latest coder level, whether a modifier is added) in a subquery, and computes the
  outcome over it. Postgres pulls such a subquery up into the outer query and puts the expression in place of
  every reference to its column, so each mention of `audited` or `billed` in the outcome ran its sub-select again:
  the outcome compares the two by E/M family and rank, each a `CASE` over every E/M code, so a note with a verdict
  could run the verdict and billed-code lookups hundreds of times. The cost grows with the notes audited, which
  fits pages getting slower as a project is worked. Every lookup already has its index
  (`ix_audit_verdicts_note`, `ix_audit_coder_levels_project`, the unique keys of `code_sets` and `suggestions`,
  `ix_notes_project`), so no index and no migration are added.
- **Fix.** The per-note select is a `MATERIALIZED` common table expression (`WITH … AS MATERIALIZED`), which
  Postgres computes once and never pulls up, so each lookup runs once per note and the outcome reads plain
  columns. Every caller gains: the notes page, `visit_groups` (the project list and a project's figures), the CSV
  and coder-level matching. `audit_rows` keeps its signature and columns.
- **One statement a page.** `audit_notes.project_notes` reads the page and its total together
  (`count(*) OVER ()` beside the rows); only a page past the end, which has no rows to carry the total, counts on
  its own. Its signature and answer are unchanged.
- **Tests** (`tests/api/test_audit_queries.py`, Postgres on CI): a page runs one statement over the notes' levels
  and returns its total; a page past the end is empty with the full total; and the plan of the outcome looks up
  `audit_verdicts` in one place.
- No production plan was read for this change, and the plan test passes whether or not the planner repeated the
  lookups before, so it guards the fix without proving the cause. If a
  page is still slow after release, `EXPLAIN (ANALYZE, BUFFERS)` of the page's statement (as
  `tests/api/test_audit_queries.py` compiles it) through the break-glass `psql` task (OPERATIONS, Where to look) is
  the next step.

## Code

`backend/app/adapters/gemini_failures.py` (new: retries, failure classification and the refusal text, moved out
of `gemini.py`), `backend/app/adapters/gemini.py`, `backend/app/ai/contracts.py`, `backend/app/core/config.py`,
`backend/app/services/audit_rows.py`, `backend/app/services/audit_notes.py`; tests in
`tests/ai/test_gemini_failures.py`, `tests/ai/test_answer_format_limits.py`, `tests/ai/test_gemini_adapter.py`,
`tests/api/test_failed_reads.py`, `tests/api/test_audit_queries.py`.

## Amended 2026-12-15

A review of reading found four more faults. Each is fixed here.

- **A read without its visit level counted as a matching note.** When the E/M part of a read failed, the rest of the
  read was kept with no visit finding, so the note could be placed as Level correct, approved automatically, and an
  audit note counted as Level correct. Now `findings.build_findings(..., failed_sections=)` adds a `review` visit
  finding for such a read (`visit_level.unread_visit`): titled "Visit level not read", it keeps the billed code with
  `detail.level_unread` and has no level group. The note goes to a coder headed "Visit level not read"
  (`routing._change_headline`), and approving it is refused until the billed level is kept with a reason (the
  `review` rule of `approval.is_unconfirmed`). `auto_approval` also refuses any note whose current read lists `em`
  in `failed_sections` (`analysis_records.level_unread`), which covers notes read before this change; those notes
  keep their old findings until they are read again. Read again offers itself for such a ready note
  (`review_actions._read_again_reason`, reason `visit level`), and the note screen shows "Bodha could not read the
  visit level." with Read again above the findings. Editing the billed codes keeps the finding.
- **The schema fallback hid real refusals.** Any 400, and a 500 after its tries, was sent again without the schema,
  and a request the SDK refused before sending was treated the same way. Now only an HTTP 400 whose message names
  the schema is sent again without it (`gemini_failures.blames_schema`). Any other 400 fails the call as
  `ModelRequestRejected`, and a 500 after its tries fails it as `ModelUnavailable`. An SDK `ValueError` or pydantic
  `ValidationError` is logged as an error, naming the fields and error types, never their values (`refusal_text`).
  The call then fails as `ModelRequestRejected` ("Gemini generate_content was refused before it was sent
  (ValidationError).") with the SDK's error dropped from the chain (`raise … from None`), so its input never reaches
  a traceback, Sentry or `analyses.error`. The read fails for good, as for any rejected request. The fallback's warning starts with `SCHEMA_FALLBACK_WARNING`, and the watch module counts
  it in the `SchemaFallbacks` metric (one log metric filter per api, worker and reader log group; the app module
  now outputs `log_groups`). The `schema-fallback` alarm notifies the alerts topic on the first one in five minutes.
  No plan or apply was run.
- **The signature check could outlast the request.** It used the reading client's 180 s calls and three tries
  inside an API request that the load balancer cuts at 60 s. `image_models.build_image_model` now builds a Gemini
  client with no retries and bounds the whole check at `IN_REQUEST_MODEL_SECONDS` (45 s, `BoundedImageModel`).
  Past that, the check raises `ModelUnavailable` ("The image check took longer than 45 s."), which the capture
  already answers as unavailable.
- **A read cut off lost its spend.** When `AI_JOB_TIMEOUT_SECONDS` cancelled a read, the tokens of the calls already
  answered were not recorded. The worker now reads through `ai.metering.MeteredClient`, which keeps every reply, and
  `_record_spent` takes those replies, else the replies the error carries. The tokens of the call that was cancelled
  in flight are still unknown, since Gemini never answered it.

Code: `backend/app/adapters/gemini.py`, `gemini_failures.py`, `image_models.py`, `backend/app/ai/metering.py`,
`backend/app/core/config.py`, `backend/app/worker.py`, `backend/app/services/finding.py`, `visit_level.py`,
`findings.py`, `routing.py`, `analysis.py`, `analysis_records.py`, `review_actions.py`, `auto_approval.py`,
`infra/tofu/modules/watch/main.tf`, `infra/tofu/modules/app/interface.tf`, `infra/tofu/envs/production/main.tf`;
frontend `features/note-review/permissions.ts`, `strings.ts`, `components/StatusBanner.tsx`, `ReviewHeader.tsx`.
Tests: `tests/ai/test_gemini_adapter.py`, `tests/ai/test_gemini_failures.py`, `tests/adapters/test_image_models.py`,
`tests/infra/test_watch_alarms.py`, `tests/api/test_paid_model_output.py` (a read cut at its limit keeps the spend
of its finished call), `tests/api/test_unread_visit_level.py`; frontend `permissions.test.ts`,
`levelUnreadBanner.test.tsx`.
