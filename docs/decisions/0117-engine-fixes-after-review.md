# 0117 Engine fixes after review: no level raised without evidence, the coders' rows behind one setting, and paid model output kept

Date: 2026-12-13

## Context

A review of the visit-level engine after [0110](0110-visit-level-fixes-of-12-december.md) found rules, live in
production, that could raise a visit level without evidence, text that could still contradict Bodha's own level,
provider questions screened only on display, and paid model output recorded nowhere. Every case below is synthetic.

## Choice

### 1. Multiple morbidities requiring intensive management (amends 0110 section 7)

- `services/morbidities.py` is the one home of the convention. It counts only when three **different** serious
  problems (counted at Moderate or higher) each have their **own** plan quote showing an **active change** at this
  visit: a drug started, stopped, held or its dose changed (with a dose, or a drug the same reading names as
  started, stopped or changed), a test ordered (not a routine or weekly check), IV therapy started, or a transfer to
  the emergency department or hospital decided. A clause with continued, standing or unchanged orders, a hold with
  parameters ("hold for SBP < 100"), an as-needed dose, or history words ("since hospitalization", "was", "prior")
  never shows a change; "closely", "q6h", "admit", "hospital" and "orders" no longer count on their own.
- Different conditions: `services/conditions.py` gives each problem a condition key (filler and state words
  dropped, abbreviations mapped: CHF, HF, HFrEF and heart failure; HTN; DM and T2DM; COPD; CKD, ESRD and renal;
  AFib; CAD; HLD; UTI; PNA and others). Two problems with the same key or a shared six-letter stem are one
  condition, and two problems whose plan quotes are the same line (or one inside the other) share one plan. The
  same key also replaces the exact-name rule for problems listed twice (`counted_once`).
- It applies to nursing facility and hospital families only (`codes/em.FACILITY_FAMILIES`, `is_facility_visit`,
  of the code the reading rebuilds), where the coders' convention comes from (why `not_facility_visit`).
- It counts in the Problems table only. `multiple_morbidities_intensive` is no longer a risk kind: the prompt says
  it is never a risk item, and a stored reading that still has one shows it as `unknown_kind`, not counted.
- No ICD-10 category is used: the E/M problems carry no code. Condition keys are the stand-in.

### 2. Listed problems and the coders' Low rows (amends 0078 and 0110)

- A problem marked `no_plan` (listed, not evaluated or treated) or `managed_elsewhere` never counts, not even
  pooled as one Low problem. A problem with a generic plan and an unevaluated assessment (`generic_plan`) still
  pools to one Low problem at most, as [0078](0078-evidence-locked-visit-levels.md) set.
- A plan whose only specific words are a condition, a body system or a drug class ("continue BP meds", "continue
  statin") is generic.
- `medication_review`, `iv_fluids`, `referral` and `chronic_wound_debridement` (`codes/mdm.CONVENTION_RISK_KINDS`)
  count only while the practice keeps its coders' conventions (why `convention_off`). A medication review needs the
  words reviewed or reconciled, so "continue current medications" is never one; IV fluids need an IV word, saline,
  lactated Ringer's, D5W, a bolus or clysis.
- The AMA rows of `codes/mdm_tables.TABLE_ITEMS` lose IV fluids, medication review, referral and the wound row; they
  move to `CONVENTION_ITEMS` (risk Low and High), shown in the prompt as the practice's convention and in the
  coders' recommendation only while the setting is on. `ELEMENT_NEEDS` for risk no longer names them.
- **The setting is renamed** from `count_multiple_morbidities` to `practice_coder_conventions` ("Count the practice
  coders' rows: multiple morbidities, medication review, IV fluids, referral and wound debridement"), on by default
  as before. It is stored as `Practice.setup["coding_conventions"]["practice_coders"]`; a practice that saved the
  earlier key `multiple_morbidities` keeps its value until it next saves, when the earlier key is removed. No
  migration. `Encounter.multiple_morbidities` is now `Encounter.practice_coders`, and `count_evidence`,
  `em_finding` and `visit_findings` take `conventions`.

### 3. Drug names (amends 0110 section 1)

- The drug-name words must appear **in order and next to each other** in the quote once dose, form, frequency,
  placeholder words (and salt words, unless the name is a salt) are removed from both. A name in brackets is an
  alternative ("venlafaxine (Effexor XR)" counts on either name).
- A name whose remaining words are only conditions, body systems or drug classes is refused
  (`drug_names.is_condition_or_class`): diabetes, BP, pain, psych, thyroid, cholesterol and the like; anti- class
  stems (antihypertensive, anticoagulant, antidepressant and others), diuretic, statin, inhaler, steroid, opioid,
  benzodiazepine, beta blocker, ACE inhibitor and the like. Insulin is a drug and counts. The anti- rule names class
  stems rather than every word starting with anti, so brands such as Antivert still count.

### 4. The wound-debridement row

`services/wound_risk.debrides_many_wounds` counts only with: no negated debridement (no, not, declined, deferred,
held, unnecessary and the like near it); a sharp, excisional, surgical or selective debridement (an enzymatic
debridement such as Santyl is not one); bone involvement (bone, osseous or osteomyelitis); a chronic, severe or
non-healing wound; and four or more wounds counted in words or digits (4 to 20) before a plural wound word, never
an age ("86 yo"), a number after "wound" or "stage" ("wound #4"), or a measurement. Behind the practice coders'
setting.

### 5. Visit type from the billed code (amends 0110 section 4)

`ReviewInputs.visit_type_source` is `person` (a person chose it), `billed_code` (taken from the billed visit code,
the note change "from billed code …" by Bodha) or `setting` (the batch or intake setting), from the note's latest
visit-type change (`visit_types.visit_type_source`). The encounter context sends it as `visitTypeSource`, and the
analysis context keeps it. The E/M task treats the visit type as ground truth only for `person` and `setting`; for
`billed_code` it confirms initial or subsequent (new or established) from the note's own statements and codes the
family the note shows, so the existing different-family finding (`replace`) fires.

### 6. Modifier AI

- The conditions are in the general modifier rules of the E/M task (STEP 5): an initial nursing facility or
  hospital visit, a Medicare or Medicare Advantage payer, a physician (not an NP or PA) billing it, and the note's
  words naming that physician attending, admitting physician or physician of record, quoted in evidence. The
  Medicare payer step points to them.
- On the server (`code_additions.principal_physician_shown`) AI is added only when the encounter's payer plan is
  `medicare` or `medicare_advantage`, the billing provider's credential is MD or DO
  (`codes/credentials.is_physician`, `PHYSICIAN_CREDENTIALS` moved there from `claim_checks`), and one of its
  evidence quotes **found in the note** (`ModifierSuggestion.found`, set by `evidence.verified_em`) names the role
  and either speaks in the first person or holds the provider's name. Otherwise it is a review item with default
  keep. `Encounter` gains `payer_plan`, `physician` and `provider_name` (`coding_conventions.encounter_for(note,
  practice, provider)`; analysis now builds it with `encounter_of`).

### 7. The coders' verdict per table (amends 0110 section 7)

With no problem counted, the problems row is "Required component absent" and the other two show what they are
(two tables cannot carry the level without a problem). Under a time basis the MDM rows carry no verdict and no Met
or Short (`level_card.level_rows(..., timed=True)`); the time row keeps its Met.

### 8. The recommendation under a time basis

`level_tables.level_recommendation(count, supported, target, LevelBasis(conventions, timed, time_need))` writes the
supported code from the final level: "Documentation supports only 99309 by total time (Low MDM)." when time set
it, "Documentation supports only 99309 (Low MDM)." when the code differs from the MDM code, else the 0110 form. The
time option is part of the recommendation ("… Or document a total time of 45 minutes or more on the date of
service. Document only work actually done at this visit."), so the audit's level line and the Why's "What would
change it" (now the recommendation alone) carry it. Bodha's level line says "(by total time)" under a time basis.

### 9. Audit text (amends 0110 section 3)

- New level patterns: "above (the) documentation", "level above", "higher level" (a billed-higher claim),
  "complexity" (as an MDM word and a level topic), and "level 1" to "level 5" or "level I" to "level V" (a level
  number is always dropped; "level 4.2" is a value, not a level).
- With no visit finding every level statement is dropped, as with an unconfirmed level, and the E/M coding check
  reads Warning with the "Could not confirm" line.
- Stored audit findings are aligned when read: `placement.current_findings` passes them through
  `audit_wording.aligned_findings`, which rewrites `audit_risk` and `audit_finding` rows built before this change
  (rows built now carry `detail.aligned` and are left as stored), so a pre-2026.12.3 "Upcoding" title never shows.
  The note view already aligned the report's audit section.

### 10. Provider questions

- The word screen runs when a question is **sent** (`addenda.provider_wording`): every chosen question, edited or
  as Bodha wrote it, written questions, the follow-up questions after a provider's answer and an expired request
  asked again. A question text that fails is refused with "a question to the provider never mentions billing,
  coding, codes, visit levels, complexity, audits or payers: edit it before sending"
  (`written_questions.NO_LABELS`), since the coder can edit it. The coder cannot edit a topic or an answer option,
  so a topic that fails (a diagnosis name with its code, the earlier "Visit level") is replaced by the topic of the
  question's own words, and an option that fails is left out ("Other" always stays).
- `LABEL_WORDS` widens to any word containing "bill", coder(s), complexity, CMS, denial, insurer, overpay…, modifier,
  E&M, and "level 1" to "level 5" or "level I" to "level V"; "full code", "no code" and "code status" are clinical
  and pass.
- The follow-up question's topic "Visit level" is now "Additional documentation for this visit".

### 11. Run-to-run consistency

- Every Gemini call runs at `GEMINI_TEMPERATURE` (default 0), `GEMINI_SEED` (20261213), `GEMINI_THINKING_BUDGET`
  (8192 tokens) and `GEMINI_MAX_OUTPUT_TOKENS` (65536) (`adapters/gemini_generation.py`). Each reply and the stored
  run (`analysis.generation`, the prompt record) keep the temperature, seed, thinking budget and output cap.
- A problem is counted from the whole assessment item that holds its found quote (`ai/assessment_lines.py`,
  `ProblemEvidence.assessment_line`): the numbered item or line, from the quote to the end of its sentence, cut
  before another problem's quote, so "Hypertension" and "Hypertension, stable" quotes of "2. Hypertension, stable,
  BP 128/74 today." give the same answer.
- A quote found only under a problem-list, history or medication-list heading is `listed_only`: it is never an
  evaluation. The prompt no longer says both "never quote the problem list" and "report it with the words that list
  it": a condition only in the history or problem list is not reported; a bare assessment name is reported and not
  counted.
- Each evaluation case records `schema_fallbacks` (calls sent with a schema that came back from the retry without
  it), summed in the run summary.

### 12. Visit levels from 1 Jan 2023 (amends 0113)

`codes/em.VISIT_RULES_FROM = date(2023, 1, 1)`; `visit_rules_gap(day)` reads "Visit levels before 1 Jan 2023 follow
the older E/M rules". `codes/service_dates.service_date_gap` gives it before `code_set_gap` and is used at upload,
in the upload preview (`code_set_gap` field) and for every intake channel (email, folder and EHR, through
`uploads._check_plan`). Before the model call the analysis raises `VisitRulesUnavailable`, a permanent failure
(never retried, never paid); evaluation runs report it as a case error. October to December 2022 visits are no
longer read. `service_dates.first_readable_date()` is 1 Jan 2023.

### 13. Paid model output is kept

- `ModelError` carries `spent` replies. The Gemini adapter reads the token counts before it raises for an answer
  cut at the output limit or refused, so `ModelTooLong` and `ModelRefused` carry them.
- A top-up call over the quota no longer stops the read: like any other top-up failure, the first call's sections
  are kept and only the missing ones are failed, and the tokens a failed top-up spent are kept with the run.
- When a read fails with spent tokens, the worker adds them to the analysis (`services/model_spend.add_spend`:
  tokens, cost, price snapshot, model) before recording the failure, so HQ spend and the costly-note alarm see them;
  a successful read adds its tokens to any spent before on the same analysis.
- A read the quota refuses is still put back without spending an attempt, but after `AI_QUOTA_REFUSALS` (12)
  failure rows or `AI_QUOTA_HOURS` (24) since its first one it fails with "The model's quota kept refusing this read; read it again once the quota allows."
  (`job_control.quota_given_up`).

### 14. Prompt version

`PROMPT_VERSION` 2026.12.4.

## Follows

- Amends [0078](0078-evidence-locked-visit-levels.md) (listed problems no longer pool), [0110](0110-visit-level-fixes-of-12-december.md)
  (sections 1, 3, 4 and 7), [0111](0111-parallel-reading.md) (a top-up over the quota keeps the first call, and a
  read refused for the quota fails after 12 refusals or 24 hours) and [0113](0113-bulk-audit.md) (visits before 1
  Jan 2023 are refused).
- The API renames `count_multiple_morbidities` to `practice_coder_conventions` on the review settings, and the
  evaluation summary and case results gain `schema_fallbacks`. `frontend/openapi.json` and `src/lib/api/schema.ts`
  are regenerated.
- The gold set should be read again: GS-63 keeps AI (Medicare, an MD, "I am his attending physician"), and the
  run-to-run rate is the number to compare with 81% and 89%.
- Not done: no ICD-10 category per E/M problem; the provider's name check for AI is a word match on the provider's
  name; old provider requests already sent are not screened again on display.
- Files: `backend/app/services/morbidities.py`, `conditions.py`, `em_problems.py`, `em_evidence.py`,
  `drug_names.py`, `wound_risk.py`, `code_additions.py`, `coding_conventions.py`, `finding.py`, `findings.py`,
  `visit_level.py`, `level_card.py`, `level_tables.py`, `audit_wording.py`, `placement.py`, `written_questions.py`,
  `addenda.py`, `level_followups.py`, `visit_types.py`, `analysis.py`, `analysis_records.py`, `model_spend.py`,
  `costly_notes.py`, `job_control.py`, `evaluation_runs.py`, `evaluation_scores.py`, `uploads.py`,
  `upload_preview.py`, `practice_setup.py`, `claim_checks.py`; `backend/app/worker.py`; `backend/app/ai/review.py`,
  `errors.py`, `contracts.py`, `evidence.py`, `assessment_lines.py`, `prompts/em.py`, `em_mdm.py`, `payer.py`,
  `context.py`; `backend/app/adapters/gemini.py`, `gemini_generation.py`; `backend/app/codes/em.py`, `mdm.py`,
  `mdm_tables.py`, `modifiers.py`, `credentials.py`, `service_dates.py`; `backend/app/core/config.py`;
  `backend/app/api/bodies.py`, `responses/review_records.py`, `responses/evaluations.py`;
  `frontend/src/features/setup/strings.ts`, `reviewSettingsForm.ts`, `features/note-review/strings.ts`.
- Tests: `backend/tests/services/test_risk_conventions.py`, `test_em_problems.py`, `test_em_evidence.py`,
  `test_drug_names.py`, `test_level_tables.py`, `test_finding_why.py`, `test_audit_wording.py`,
  `test_written_questions.py`, `test_principal_physician.py`, `test_line_agreement.py`;
  `tests/ai/test_assessment_lines.py`, `test_visit_level_prompts.py`, `test_review_bundle.py`,
  `test_gemini_adapter.py` and the version in `test_evidence.py`, `test_meat_elements.py`, `test_review_payer.py`;
  `tests/api/test_paid_model_output.py`, `test_written_questions.py`, `test_visit_types_from_billed.py`,
  `test_audit_code_sets.py`, `test_audit_reports.py`, `test_large_uploads.py`, `test_parallel_reading.py`,
  `test_reproducible_runs.py`; `tests/codes/test_service_dates.py`, `test_mdm.py`; frontend
  `features/setup/__tests__/ReviewSettingsPanel.test.tsx`, `features/audit/__tests__/ProjectProgress.test.tsx`,
  `features/upload/__tests__/projectFolders.test.ts`, `uploadEdits.test.ts`.

Amended 2026-12-23 by [0180](0180-money-and-claims-that-settle-once.md): a price that changed between attempts of one
read is kept beside the first.
