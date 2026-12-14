# 0110 Visit-level fixes of 12 December: drug names, problems the assessment evaluates, audit text that follows Bodha, visit type from the billed code, and the coders' tables

Date: 2026-12-13

## Context

On 12 December a physician reviewed real nursing-facility notes where a manual coder gave 99309 and Bodha gave
99308. Probing the stored readings (aggregated; no patient data is in this record) found:

- **Drugs.** Two prescription-drug risk items were not counted, with why `no_drug_named`:
  `em_evidence.is_named_drug` required the model's whole drug name to appear, word for word and in order, in its
  quote. The names were four words, two drug-name words and two form or connective words (such as "XR" and
  "and"); every drug-name word was in the quote but one form word was not. Counting them makes risk Moderate and
  the level 99309. The physician wants brand and generic names both to count.
- **Problems.** Three separate causes: (a) problems with an assessment quote but no plan quote were dropped with why
  `no_plan` (one note had three stable chronic illnesses the assessment evaluated); (b) a plan quote not found in
  the note was cleared and the problem then fell to `no_plan`; (c) diagnoses the diagnoses task marked `supported`
  (assessed plus monitored, evaluated or treated) were missing from the E/M problem list of the same reading.
- **Audit text.** The model-written audit said "MDM only supports 99309" and "upcoding" while Bodha's rebuilt level
  ([0078](0078-evidence-locked-visit-levels.md)) said 99308.

The owner added three inputs, all generic clinical content:

1. **The 2024 CPT E/M MDM table** the practice uses (level by 2 of 3 elements; nursing facility Low 99308,
   Moderate 99305 or 99309, High 99306 or 99310), with exact column names for the three elements and the rows of
   each level, and one practice row under High risk: "Minimum of 4+ chronic wounds in severe intensity for bone
   debridement".
2. **A long-term care documentation guide** (educational): what a low, moderate and high visit usually documents
   (each diagnosis acute or chronic with its status, drug names and dose changes, pertinent results discussed when
   no prescription drug is managed, the reasoning, why the patient is at high risk, the emergency transfer story)
   and the pearl that MDM rests on the management of each condition, not the number of diagnoses.
3. **The practice coders' method**, from an audit workbook of 3,217 audited nursing-facility visits analysed on the
   owner's machine (it holds patient data and never leaves it): for the billed level's MDM each table (Table A
   problems, Table B data, Table C risk) is "Required component present", "Required component absent" or "Not
   required" (2 of 3 decide); a checklist of items marked Yes or Not mentioned; one recommendation template; and
   checks for modifier 25 with advance care planning, 99498 time, and a code written in the note that differs
   from the claim. For calibration only: of billed 99310 about two thirds were audited 99309 and a third stayed;
   most 99309 stayed. Nothing hard-codes this mix.

## Choice

### 1. Drug names, brand or generic

- `services/drug_names.py` is the one home of the drug-name rule (moved out of `em_evidence`). A drug counts when
  every drug-name word of the model's name appears as a whole word in its own quote, and at least one such word
  exists. Not drug-name words: any word with a digit (doses), units, dosage-form and release words (tab, capsule,
  ER, XR, SR, HCl, extended, release and the like), routes, frequency words and connectives, and the placeholder
  words of `GENERIC_DRUG_WORDS` plus "reviewed", "list", "no", "changes" and the like. Salt words (succinate,
  sodium, potassium, chloride and the like) are optional unless they are the whole name (potassium chloride).
  "current medications", "meds", "medications reviewed", "current regimen" and every `GENERIC_DRUG_WORDS` entry
  are still refused. There is no brand or generic dictionary: the name must be the one the note writes.
- The E/M prompt asks for each drug exactly as the note writes it, brand or generic, one drug per item.

### 2. Problems from the assessment and plan (amends 0078)

- **AMA "problem addressed".** A problem is addressed when it is evaluated or treated at the encounter; a notation
  that another professional manages it, or a bare list, does not qualify. So a problem the assessment evaluates now
  counts at its category's level without a plan line of its own, but only when its assessment quote is found in
  the note and shows evaluation at this visit: a status (stable, worsening, at goal, uncontrolled, improving), a
  finding with a value (BP 128/74, creatinine 1.3, TSH 2.1), an assessed symptom, or a decision, test or change
  (`em_problems.assessment_evaluates`; the problem's own name words are removed first, so "HTN", "Hypertension
  (I10)" and "History of hypertension" do not count). A specific plan still counts as before; a generic plan no
  longer keeps an evaluated problem from counting. A problem whose assessment names another professional as
  managing it ("followed by nephrology") counts only with a plan of its own (why `managed_elsewhere`). Problems
  that still do not count keep their reasons on screen: `no_plan` now reads "listed, not evaluated or treated at
  this visit", `generic_plan` "the plan names nothing specific to it, and the assessment does not evaluate it".
- Cause (b) follows: a plan quote not found is still cleared and recorded in `em.unverified`, and the evaluated
  assessment counts on its own.
- **Reconciled with the diagnoses task.** A diagnosis the same reading marks `supported` whose condition is not among
  the E/M problems (no shared condition word, by a six-letter stem, in a problem's name or quotes, no shared quote,
  and not a problem the reading listed but whose quote was not found) is shown as a "not counted: not listed as a
  problem" item (kind `diagnosis`, why `not_listed`, with its MEAT quotes that were found). It is never counted and
  never given a category. The prompt asks the E/M problems to include every condition the diagnoses list marks
  supported.
- **A divergence, on purpose.** For the E/M count a status word alone ("Hypertension, stable") is an evaluation, as
  the owner's rule says; for the diagnoses task a status word alone is still `unsupported`
  ([0078](0078-evidence-locked-visit-levels.md), [0108](0108-meat-by-element.md)), because ICD support asks for
  monitoring, evaluation or treatment. A depression line "stable" can count as a problem addressed while its code
  is not suggested.
- `services/em_problems.py` holds the problem rules, `services/counted_items.py` the `CountedItem` both modules
  build, and `services/clinical_words.py` the word patterns (responses, symptoms, measures, doses) the drug effect
  and the problem evaluation share.

### 3. Audit text follows Bodha's level

- `services/audit_wording.aligned_audit(audit, visit)` runs where audit text is shown: on the findings built from a
  reading (`findings.build_findings`, so risk areas and findings rows) and on the note detail's audit section
  (`note_view`). The stored reading is never changed; ids stay those stamped at reading time.
- Words: "upcoding", "upcoded", "downcoding", "downcoded" (and over- or under-coding) become "billing higher",
  "billed higher", "billing lower", "billed lower" in every audit text ([0104](0104-note-review-in-four-tabs.md)).
- Levels: a sentence that names an E/M code other than Bodha's supported code and the billed code, an MDM level
  other than Bodha's, or a billed-higher or billed-lower claim against Bodha's verdict is dropped. A text left empty
  takes Bodha's own line (risk titles the short line, finding text the advice, a finding title "Visit level",
  suggested chart text and recommendations nothing). The coding check about the E/M level is Bodha's: status Pass
  (level correct), Fail (billed higher) or Warning (anything else), and its finding is Bodha's line, for billed
  higher the coders' recommendation (section 7). With no confirmed level every level statement is dropped.
- Severities, routing and the raise guard are unchanged: `has_critical_risk` still reads the stored audit, so a
  critical audit risk still holds a raise even when its text was rewritten. A guard fails closed.
- The audit prompt no longer names an "Upcoding" risk ("Billed level above the documentation"), never states a code
  or an MDM level as supported, never uses the banned words, and names the documentation by table.

### 4. Visit type from the billed code

- `codes/em.py` names a visit type for each family: office and home new "New patient", established "Established
  patient"; nursing and hospital initial "Initial visit", subsequent "Subsequent visit", discharge "Discharge";
  consultations "Consultation"; 99234-99236 "Admitted and discharged the same day". Emergency and critical care have
  none (no new or established distinction).
- At upload (and so for email intake and the EHR connection, which upload the same way) the note's visit type is,
  in order: a person's per-file choice; else the first billed E/M code's visit type; else the batch's (or intake
  setting's) visit type. When the billed code sets it, a note change records the batch value, the new value and
  "from billed code 99304", by Bodha (no person); a per-file choice is recorded as "chosen at upload" by the person.
- When billed codes are edited, the visit type follows the new first E/M code unless a person ever set it (a note
  change by a person), the change is recorded the same way, and the note is read again (reason `visit_type`),
  because the visit type steers the reading.
- The upload screen no longer guesses: its TypeScript table of new and established codes is gone (one table, in
  `codes/em.py`), the per-file select's empty choice reads "Automatic", and only a person's choice is sent. The
  visit-type list on screen gains the new words.
- Notes read before this change keep their visit type until a person or a billed-code edit changes it.

### 5. High risk: four or more chronic wounds debrided

- Risk kind `chronic_wound_debridement` (High; "Bone debridement of four or more severe chronic wounds"). It counts
  only when its found quotes show a count of four or more wounds or ulcers (digits or words; "stage 4", "grade 4"
  and measurements such as "4 x 3 cm" are not counts) and a debridement; else why `wounds_not_shown`.

### 6. Prompt version and the demo

`PROMPT_VERSION` 2026.12.3. The demo adapter names its one problem after the note's diagnoses so its readings show
no "not listed" items, and its outcomes and lanes are unchanged.

### 7. The practice's reference table and the coders' method

- **Counting stays on the CPT table** (document 1). Checked row by row against `codes/mdm.py` and `codes/em.py`:
  the problems, data and risk rows, 2 of 3, the data categories (any combination of 2 for Limited, of 3 for
  Moderate, with the independent historian in Category 1 at Moderate), and the nursing facility codes already
  matched. Mismatches fixed: the Low row "1 acute, uncomplicated illness or injury requiring hospital inpatient or
  observation level of care" was missing (new category `acute_uncomplicated_inpatient`, Low); the practice's
  wound-debridement row (section 5). Kept although document 1 does not list them, because the AMA table does:
  minor surgery without risk factors (Low), elective major surgery with risk factors and emergency major surgery
  (High).
- **Column names.** The three elements are named as the table's columns everywhere a person reads them: the prompt
  (rendered from `codes/mdm_tables.TABLE_ITEMS` and `codes/mdm.ELEMENT_NAMES`, so prompt and counting share one
  table), the visit reasoning, the Why rules, the Visit level rows, the Overview meters and the provider's page.
- **Guidance from document 2** goes where Bodha tells people what to document: the E/M task's `next_level_needs`,
  the audit task's words section, the CDI task (queries ask what was done or found, never suggest an answer, and
  offer Other and Unable to determine), the diagnoses task's suggestion (acute or chronic and status), and the
  fixed provider questions for a billed-higher visit (acute or chronic; drug name and dose change). Its
  "3 pertinent laboratory values" and "2-3 chronic illnesses requiring active management" are documentation
  pearls, not counting rules: counting stays on the AMA table.
- **The coders' verdict per table (A).** Each Problems, Data and Risk row of the visit level carries `component`
  at the billed level: `present` when the element meets the billed level's MDM, `not_required` when it does not
  but the other two do, else `absent`. The Visit level row shows "Required component present", "Required
  component absent" or "Not required"; Time and readings made before keep Met or Short. The verdict's words stay
  Bodha's (Billed higher, Billed lower); the stored verdict values keep their names.
- **The coders' checklist (B).** `codes/mdm_tables.CHECKLIST` maps Bodha's categories and kinds onto the coders'
  rows, marked Yes or Not mentioned from the counted items (`level_tables.checklist_marks`, the visit's
  `detail.checklist`, shown under the Visit level row). Table A: Stable / uncomplicated (Low and straightforward
  problems); 2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem (Moderate, or two stable chronic
  illnesses); Severe Exacerbation / Life threatening / Multiple morbidities (High). Table B: Tests – Order / Review
  (test results, tests ordered and outside notes), Independent Historian, Independent test interpretation,
  Discussion of management with external provider. Table C: OTC / PT / OT / IV fluids / Medication reviewed /
  Referral (Low); Prescription drug management / minor procedure (Moderate; the coders' "minor procedure" is
  minor surgery with risk factors, minor surgery without them stays Low as the AMA table has it); Multiple
  morbidities requiring intensive management / Decision for major surgery / Decision for hospitalisation /
  Hospital transfer (High; a transfer is a decision about hospitalization). New Low risk kinds `iv_fluids`,
  `medication_review` and `referral`, each counted only when its found quote shows it (why `kind_not_shown`).
- **The coders' convention: multiple morbidities (B).** "Multiple morbidities requiring intensive management"
  counts High in Table A and Table C (`multiple_morbidities_intensive`, a problem category and a risk kind). It is
  the practice coders' convention, not the AMA table. It counts only with found quotes and only when at least three
  other problems are counted at Moderate or higher, each with a plan of its own that starts, stops or changes
  treatment, orders, gives IV therapy, transfers or monitors closely (why `not_intensive`), never for a long problem
  list. It sits behind a practice setting, "Count multiple morbidities requiring intensive management as High", on
  by default, which admins can switch off in the review workflow settings (why `convention_off`). The setting is
  kept in `Practice.setup["coding_conventions"]`, so there is no migration, and reaches the count through
  `Encounter.multiple_morbidities` (`services/coding_conventions.encounter_for`) for readings, billed-code edits,
  blind audits and evaluation runs alike.
- **The coders' recommendation (C).** `level_tables.level_recommendation` writes "Documentation supports only Low MDM
  – 99308. To meet Moderate MDM, document: Table A (any one element should qualify): (i) … ; and/or Table B (any
  one element should qualify, any two for High): … ; and/or Table C (any one element should qualify): …", listing
  only the tables short of the target, followed by "Document only work actually done at this visit." The target is
  the billed level for a billed-higher visit, else the next level up. It is the visit's `detail.recommendation`,
  leads the Visit level row for billed higher, is the first line of the Why's "What would change it" (a total-time
  option follows when the family has one), and is the audit's level line for billed higher. It names table rows,
  never answers, so it stays non-leading; the provider sees only the fixed questions.
- **The coders' other checks (D).** Modifier 25 on the visit code billed with 99497 or 99498: new claim rule
  `acp_visit_without_25` (risk, any payer). 99498 time: the E/M task already counts each add-on unit from documented
  time and the billed-code review judges 99498 on its own; added, when the reading counts 99497 but fewer units of
  99498 than billed and the review kept it, a "Lacking time for 99498" removal the coder opts into (default keep).
  A visit code written in the note text (after "CPT", "code", "level", "billed", "visit" or the like) that differs
  from the billed visit code: a "Note documents 99310; claim bills 99309" item for the coder (`note_code`, action
  review, no code to change, so it sends the note to a coder without blocking approval).

## Follows

- Amends [0078](0078-evidence-locked-visit-levels.md) (problems the assessment evaluates count; the drug rule; the
  audit no longer states a level), [0104](0104-note-review-in-four-tabs.md) (the words rule reaches the audit text;
  the element names; the coders' rows), [0087](0087-wider-screens-and-quicker-setup.md) and
  [0092](0092-upload-guesses.md) (the visit type follows the billed codes on the server, not on the upload screen),
  [0060](0060-ehr-connection-over-fhir.md) (an EHR note's visit type follows its billed code first).
- No migration: the setting is JSON in `Practice.setup`, the visit-type source is a `NoteChange` row, and the new
  detail keys (`component`, `recommendation`, `checklist`) live in the finding's JSON detail. The API gains
  `count_multiple_morbidities` on the review settings and the `acp_visit_without_25` rule name.
- The gold set follows the new problem rule: GS-49 and GS-52 count two stable chronic illnesses the assessment
  evaluates (problems Moderate, code unchanged, 99308); GS-56 (hypertension "stable, BP 128/74 today" beside managed
  diabetes) now expects 99309, so the mix is 25 billed correctly, 24 one level too high and 11 one level too low.
- More 99309s on nursing-facility notes whose assessments evaluate two chronic illnesses with one managed drug, and
  more High for the wound and multiple-morbidity rows where the quotes show them. The calibration against the
  coders' audit should be measured on the next evaluation run, not assumed.
- Files: `backend/app/services/drug_names.py`, `em_problems.py`, `counted_items.py`, `clinical_words.py`,
  `wound_risk.py`, `em_evidence.py`, `visit_level.py`, `level_card.py`, `level_tables.py`, `audit_wording.py`,
  `findings.py`, `note_view.py`, `visit_types.py`, `uploads.py`, `review_actions.py`, `coding_conventions.py`,
  `practice_setup.py`, `stated_codes.py`, `pattern_findings.py`, `code_additions.py`, `level_questions.py`,
  `finding_why.py`, `intake_settings.py`, `analysis.py`, `audit_samples.py`, `evaluation_runs.py`, `finding.py`;
  `backend/app/codes/em.py`, `mdm.py`, `mdm_tables.py`, `rule_sources.py`, `claim_rules.py`, `payer_rules.py`;
  `backend/app/ai/prompts/em.py`, `em_mdm.py`, `audit.py`, `cdi.py`, `diagnoses.py`, `ai/review.py`;
  `backend/app/api/bodies.py`, `responses/review_records.py`; `backend/app/adapters/demo_answers.py`;
  `tools/gold_set/cases.json`; `frontend/src/lib/labels.ts`, `features/note-review/strings.ts`, `visitLevel.ts`,
  `components/VisitLevelRows.tsx`, `VisitLevelNotes.tsx`, `features/respond/strings.ts`,
  `features/upload/uploadEdits.ts`, `strings.ts`, `components/FileRowInputs.tsx` (and `visitTypes.ts` removed),
  `features/setup/reviewSettingsForm.ts`, `strings.ts`, `components/shared/claim-checks/strings.ts`,
  `frontend/openapi.json`, `src/lib/api/schema.ts`.
- Tests: `backend/tests/services/test_drug_names.py`, `test_em_problems.py`, `test_risk_conventions.py`,
  `test_audit_wording.py`, `test_level_tables.py`, `test_visit_types.py`, `test_coder_checks.py`,
  `test_em_evidence.py`, `test_finding_why.py`; `tests/api/test_visit_types_from_billed.py`,
  `test_audit_follows_visit_level.py`, `review_helpers.py`; `tests/ai/test_visit_level_prompts.py` and the version
  in `test_evidence.py`, `test_meat_elements.py`, `test_review_bundle.py`, `test_review_payer.py`;
  `tests/codes/test_mdm.py`, `test_claim_rules.py`; `tests/tools/test_gold_cases.py`, `test_gold_report.py`;
  `frontend/src/features/note-review/__tests__/levelTables.test.tsx`,
  `features/respond/__tests__/LevelRows.test.tsx`, `features/upload/__tests__/uploadEdits.test.ts`,
  `uploadDefaults.test.ts`, `features/setup/__tests__/ReviewSettingsPanel.test.tsx`.

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

The Visit level row is gone from note review. Each table's `component` shows on its row in the Overview's "Why
99309" and in the Status of the element table under Evidence in the note; the `checklist` lines show inside
their table's row in Why; the `recommendation` leads "What 99309 needs" (or "What the next level needs") in
Why. `VisitLevelNotes.tsx` is removed.

## Amended 2026-12-13 by [0117](0117-engine-fixes-after-review.md)

Multiple morbidities count in the Problems table only, for three different conditions each with its own active change, on nursing facility and hospital visits; the risk kind is gone. Medication review, IV fluids, referral and the wound row sit behind the renamed setting `practice_coder_conventions`. Drug names read in order and never as a condition or a drug class. The wound row needs four counted chronic wounds, bone and a sharp debridement, never a refused one. The visit type from the billed code is confirmed from the note. Listed and managed-elsewhere problems never count. The audit drops level numbers, complexity and above-the-documentation claims, and stored audit rows are aligned when read.

## Amended 2026-12-14 by [0121](0121-billed-code-from-the-note-and-documentation-measures.md)

The visit code written in the note is read by one scanner (`codes/note_codes.py`) that the note-code check shares; when nothing billed holds a visit code, one code the note states becomes the billed code (reason `note`) and the visit type follows it as after a billed-code edit. A visit type a person chose, or the upload setting the billed code agrees with, keeps the level in its family. `codes_edited` counts a person's edits only.
