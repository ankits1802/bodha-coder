# 0078 Visit levels locked to verified, itemised evidence

Date: 2026-12-04

Context: ChartMate's E/M prompt leaned low, partly through mistakes in its tables (prescription drug management
as Low risk, no "2 or more stable chronic illnesses" at Moderate, "do not select 99309 when only one or two stable
chronic conditions with no data review", "when in doubt select lower"), and that matched human coders who code
99308 for a typical subsequent nursing facility visit. Bodha corrected the tables to the AMA 2021 and 2023
guidelines ([0067](0067-billed-level-rails-and-cdi-against-billed-codes.md)), but then the only brakes left were
the model's own judgement and a weak drug check, so it over-called 99309. The weak spots: `MdmElement` held only a
level and a reason; `is_named_drug` accepted any non-generic name and any decision found in the model's own quote,
and fired only when the model set `risk_from_drugs`; the prompt had no data definitions; `supported_visit` fell
back to the model's `mdm_level` when the elements were null; the billed-code review was told to agree with the
E/M task; the prompt said "Moderate is the most common level for primary care" and that the lowest subsequent
nursing facility code covers straightforward or low MDM (99307 is straightforward only); quotes and minutes were
never checked against the note; and a diagnosis was "supported" on one MEAT element, so the word "stable" passed
and HCC capture followed it. The owner's requirement: never upcode without evidence. The middle ground keeps the
AMA tables and locks the level to verified, itemised evidence counted conservatively.

## Choice

| Rule | Where |
|---|---|
| The E/M task returns evidence, not levels: `problems` (`name`, `category`, `status`, `assessment_quote`, `plan_quote`), `data` (`kind`, `item`, `source`, `quote`, `reason_quote`), `risk` (`kind`, `drug`, `decision`, `effect_quote`, `quote`), `time_minutes` and `time_quote`. The categories and kinds are the rows of the AMA MDM table, sent to Gemini as enums. `mdm_level`, `mdm_elements`, `risk_from_drugs` and `drugs_managed` are gone; reports stored before still validate (unknown keys are ignored, the lists default to empty) | `ai/contracts.py`, `ai/prompts/em_mdm.py` |
| Every quote is looked for in the note text the model read (the note, or its own transcription of a scan), folding case, whitespace, punctuation, line breaks and a word hyphenated across a line end, starting at a word (a quote cut short at its last word still matches). An item whose quote is not found is dropped; a plan, effect or historian reason that is not found is cleared; a time whose statement is not found, or does not name the minutes, is dropped. Each is kept in `em.unverified` and shown in the finding | `core/quotes.py`, `ai/evidence.py`, `ai/review.py` |
| Bodha computes each element in code from the AMA table and takes 2 of 3; a level needs at least one problem with a verified assessment | `codes/mdm.py` |
| Counting, conservatively: a problem counts with its own assessment and plan; problems without a plan of their own (none, a generic plan such as "continue current medications" or "follow up next month", or only the problem's name and status words) count together as one problem at Low at most. A plan is generic when every word of it, other than the problem's own name, status words and numbers, is a word of continuing, monitoring, following up or scheduling, in any order ("continue current medications and monitor", "will continue to monitor closely"). A problem the evidence lists twice under the same name counts once, at its best. Prescription drug management is Moderate only for a drug named in its quote, with a decision (start, stop, change, continue) and its effect assessed: a response, side-effect or symptom word, or a vital sign or lab value with a number that is not the dose. For a continued drug a symptom word must be assessed (no, denies, less, stable, well, a severity or a score such as 3/10), so the name of the condition alone ("Continue sertraline 50 mg daily for anxiety", "chronic pain") is not its effect. A bare "Continue metoprolol 25 mg BID" is Low; an unnamed drug is not counted. A code status on record ("Code status: DNR") is not a decision not to resuscitate: that risk counts only with the note's words of a decision, discussion or change. Each unique test counts once (ordered and reviewed is one, a panel is one); the facility's nursing notes, MAR, care plans and flow sheets are not external notes; staff (nurses, aides, RN, LPN, DON) count as an independent historian only with the note's words showing the patient cannot give the history, and the patient is never one; a discussion with family, informal caregivers or facility staff is not an external discussion; time counts only as a statement of total time naming its minutes: the minutes are the first number after "total time" or "total of", the number in "total N minutes", or the minutes just before "total", so "Total cholesterol 210 ... 45 minutes counseling" is not a total time | `services/em_evidence.py` |
| Lowest wins: the model's code, the verified evidence (the higher of MDM and total time, as the AMA allows either) and a lower verdict of the billed-code review each cap the level. No counted problem and no counted time gives "Visit level could not be confirmed" (action `review`), never the model's level. A code chosen on documented time with no verified time is not kept. When the model's own code is the cap, the reasoning and the Why say so ("the reading of the note gives 99308 and its verified evidence reaches 99309"), never that the billed code is above the evidence | `services/visit_level.py` |
| The billed-code review judges the billed visit code on its own; the "agree with the E/M task" instruction is removed. "Moderate is the most common level" is removed; the note on the lowest codes says 99307 is straightforward only | `ai/prompts/code_review.py`, `ai/prompts/em.py` |
| Raises are asymmetric: suggested only when the MDM from verified items reaches the higher code (never on time alone), there is no Critical audit risk (a failed medical necessity standard always adds one), and only one level above the billed code. A raise's default choice is keep, so the coder opts in, and keeping it needs no reason. A note with a raise is never auto-approved. Bodha's suggested claim for blind audits and evaluation runs carries the raise, since it is Bodha's suggestion | `services/visit_level.py`, `services/override_reasons.py`, `services/auto_approval.py`, `services/findings.suggested_claim` |
| A diagnosis is supported only with an assessment plus monitoring, evaluation or treatment specific to the condition; a status word alone ("stable", "chronic", "controlled") is unsupported. HCC capture counts only supported and needs-specificity diagnoses, so it follows | `ai/prompts/diagnoses.py`, `services/risk_adjustment.py` |
| `PROMPT_VERSION` 2026.12.1 | `ai/review.py` |

The finding keeps `detail.mdm_level`, `mdm_elements` (now computed, with the counted items as each reason),
`time_minutes` (verified and counted), `rail` and `model_code`, so the defense packet, Compliance and day checks
read as before, and adds `evidence_items` (every item with whether it counted and why not), `unverified`,
`raise_blocked`, `raise_target` and `raise_capped` ([0079](0079-visit-level-card-and-why.md) shows them).

The prescription drug rule asks for the effect on every decision, a start included: the statement of the
condition the drug treats (for a start, the finding that led to it). Bodha cannot prove that the effect statement
is about the drug's own condition; it checks that the statement is a response or a measurement in the note, and
the prompt asks the model to quote the one about that condition.

The demo model writes itemised evidence that counts to the level of its outcome: one problem quoting a plan line,
and the risk an over-the-counter drug (Low), prescription drug management with a drug and a measurement found in
the note or a limiting social determinant (Moderate), or a decision about hospitalization (High).

## Consequences

- A total-time statement that copied-text detection ([0083](0083-copied-text-across-notes.md)) finds word for
  word in three or more patients' notes by the same provider within 60 days does not count: the time item is
  kept with the reason `templated_time` (`copied_text.is_templated_time`, passed to `build_findings` as
  `templated_time`, and to `suggested_claim` for blind audits and evaluation runs, so Bodha's suggestion there is
  the one the coder saw).
- The repeated initial nursing facility visit check (`claim_checks`) reads the MDM level from the visit finding,
  since the stored answer no longer carries `mdm_level`: a repeated 99304 with straightforward verified evidence
  suggests 99307, not 99308.

- Fewer 99309s on subsequent nursing facility visits whose plans continue drugs without an assessment, and more
  visits Bodha cannot confirm when the model returns no itemised evidence: those wait for a coder instead of
  taking the model's level.
- Discharge and critical care codes, which are time-only, need a verified total time; without one the visit level
  is not confirmed. 99211 and other levels without an MDM level need at least one counted problem.
- A raise no longer moves the claim by default. Insights still counts it as billed too low; the suggested claim used
  for measurement includes it.
- Re-deriving findings from a report stored before 2026.12.1 (a billed-code edit) gives "could not be confirmed"
  for its visit level: those reports carry no itemised evidence. Reading the note again gives the new evidence.
- The gold set gains GS-51 to GS-60 (bare continue, two one-line stable problems, nursing notes, a test ordered and
  reviewed, a raise with full evidence, a raise blocked by a missing quote, "stable" alone for HCC, a total-time
  statement, a staff historian while the patient can give the history, and a panel read as one test). GS-31 now
  counts staff and family as an independent historian because of dementia (data Low, code unchanged) and GS-49
  counts its two one-line stable problems as Low (code unchanged): 60 cases.

## Amendment, 2026-12-05 (adversarial audit)

- A visit level Bodha could not confirm no longer blocks approval for good: the coder may keep the billed
  level with an override reason (`approval.is_unconfirmed`; the screen's `isBlocking` agrees). Any other billed
  code Bodha could not confirm still blocks approval until it is fixed.
- A suggested swap to a code of another family that pays more under the Medicare fee schedule (billed 99308,
  read as 99306) is held like a raise: its default is keep and `detail.pays_more` is set, so the coder must
  choose it with a reason (`findings.held_if_paid_more`, `codes.fees.pays_more`).
- The visit finding shows only quotes that were checked against the note; when nothing counts it shows none,
  never the model's own unchecked quotes.

Amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md): the provider step for a raise is the practice's choice (`ask_raise_approval`), and a raise accepted in a sampled round of billed-lower notes is asked of the provider when it is on.

## Amended 2026-12-13 by [0110](0110-visit-level-fixes-of-12-december.md)

- **Problems the assessment evaluates count.** Under the AMA definition of a problem addressed (evaluated or treated
  at the encounter; a bare list or a notation that another professional manages it does not qualify), a problem
  counts at its category's level without a plan of its own when its assessment quote is found in the note and shows
  a status, a finding with a value, an assessed symptom, or a decision, test or change for it
  (`em_problems.assessment_evaluates`). "Problems without a plan of their own count together as one problem at Low
  at most" now holds only for problems that are listed but not evaluated, or that another professional manages
  (`managed_elsewhere`). A generic plan no longer stops an evaluated problem from counting.
- **Drug names.** A drug counts when every drug-name word of its name (not doses, units, form, release, route,
  frequency or connective words) is a whole word of its quote, brand or generic (`drug_names.is_named_drug`); the
  placeholders are still refused.
- **The audit no longer states a level.** Audit text shown to people is aligned with the visit level Bodha
  rebuilt (`audit_wording.aligned_audit`); "upcoding" and "downcoding" become "billing higher" and "billing lower".
- New counted rows: the CPT table's Low "acute, uncomplicated illness or injury requiring hospital inpatient or
  observation level of care"; the practice's High "four or more chronic wounds debrided to bone"; IV fluids, a
  medication review and a referral at Low; and, while the practice keeps the convention on, multiple morbidities
  requiring intensive management at High. Each counts only with a quote found in the note.
- `PROMPT_VERSION` 2026.12.3.

## Amended 2026-12-13 by [0117](0117-engine-fixes-after-review.md)

Problems only listed (`no_plan`) or managed by another professional (`managed_elsewhere`) no longer pool into one Low problem; a problem with a generic plan still does.

## Amended 2026-12-17 by [0151](0151-verified-total-time-may-raise-one-level.md)

A counted total time may raise the visit one level, as the decision making can; the other raise rules stand.
