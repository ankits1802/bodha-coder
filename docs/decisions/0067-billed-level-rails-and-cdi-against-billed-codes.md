# 0067 The billed visit level is checked, not repeated, and the CDI review reads the billed codes

Date: 2026-11-30

Context: in the review call of 2026-11-28 a subsequent nursing facility note billed 99309 came back with a high
audit risk while its visit finding kept 99309; 99308 appeared only as the "also possible" alternative. The cause
was in two places. The E/M task asked the model to select a code from the note with the billed codes beside it,
so a model leaning on the billed level could return 99309, and `services.findings.em_finding` took the model's
code as the supported code with nothing checking it against the model's own decision-making elements; the
alternative code was shown whatever its level. The model had also counted "continue current" as prescription drug
management, the risk the 99309 rested on; the manual coders had coded 99308 because no drug was named. The
billed-code review's own verdict on the visit code was used only for its sentence (`em_reason`), never for the
level. Separately, the CDI task read the note without being told the billed codes were the provider's choice to
review, so its queries were not tied to the codes on the claim. Chartmate's review (`code_note_bundle.review_note`
with `recode=False`) reads the note with the provider's codes and runs CDI and audit against them.

## Choice

| Rule | Where |
|---|---|
| The E/M task checks the billed visit code: it works the level out from the note element by element and only then compares; the billed code is never evidence for itself; when the model hesitates between two levels, `code` is the lower and `alternative_code` the higher | `ai/prompts/em.py` |
| Prescription drug management (Moderate risk) needs each drug named with the decision about it at this encounter: started, stopped, dose changed, or continued with its effect assessed. "Continue current", "continue current medications", "continue meds", "medications reviewed" and a copied medication list are not; over-the-counter drugs are Low | `ai/prompts/em.py`, `ai/prompts/code_review.py`, `ai/prompts/audit.py` |
| The model reports `risk_from_drugs` and `drugs_managed` (`name`, `decision`, `quote`). When risk rests on drugs and no entry has a real drug name (not "medications", "meds", "current regimen" and the like) found in its own quote with a decision, the risk element drops to Low | `ai/contracts.ManagedDrug`, `services/em_support.checked_elements` |
| The level is rebuilt from the three elements (2 of 3) and any documented total time; the model's code is never kept above the higher of the two. A code chosen on time is checked on time alone. A billed-code review verdict "lower" to a code of the same family below that wins | `codes/em.highest_supported`, `services/em_support.supported_visit` |
| The visit finding's reasoning opens "Billed X; the note supports Y because ..." for lower, raise and replace; `detail.rail` records `mdm`, `time` or `code_review` when a rail lowered the model's code, `detail.mdm_level` and `detail.mdm_elements` are the rebuilt ones, `detail.model_code` keeps the model's answer, and an alternative code at or above the supported one is dropped | `services/findings.em_finding` |
| Medical necessity fails when the assessment only lists diagnoses, the plan names nothing specific ("continue current"), the note is a template, or the work does not justify the level billed. A failed medical necessity standard always adds the Critical risk "No medical necessity" if the model did not, so the note goes to compliance | `ai/prompts/audit.py`, `ai/audit.with_medical_necessity_risk` |
| The CDI task reads the note with the billed codes: a billed ICD-10-CM code less specific than the note is a gap that replaces it, and support that only the provider can settle becomes a query about the documentation (a plan that names no medication, a problem without its status, a time without a total). The query never names the code or its level. Each gap and query carries `billedCode`; Bodha keeps it in `detail.billed_code` only when that code was billed | `ai/prompts/cdi.py`, `ai/cdi.py`, `services/findings.cdi_findings` |
| From Chartmate's plan-wording rules: in a nursing facility, suggested wording never adds items of the facility's nursing care plan (Braden scale, turning schedules, support surfaces, head-of-bed elevation, wound nurse or dietitian referrals, staff education, notification parameters); pressure-injury prevention is the one sentence "Pressure injury prevention care plan as per SNF care plan." | `ai/prompts/targeting.SUGGESTED_TEXT_RULES` |
| `PROMPT_VERSION` 2026.11.9 | `ai/review.py` |

What was not taken from Chartmate: its CDI prompt is otherwise the one Bodha vendored ([0002](0002-reuse-chartmate.md)),
and Bodha's copy is already stricter (compliant, non-leading queries with tap-able options and no reimbursement
wording, which Chartmate's examples still use). Its `searchTerm` field feeds Chartmate's guideline search, which
Bodha does not have, and its chart-ready query text conflicts with Bodha's rule that an addendum is built only from
the provider's own answers.

The MDM ladder that the gold set used (`tools/gold_set/gold_levels.py`) moved into `codes/em.py` so the gold set
and the engine build a level from its elements the same way; "30 or less" and "over 30" discharge times are now
read as written.

## Consequences

- Bodha now leans lower when its parts disagree: the model's elements, documented time and the billed-code review
  can each bring the visit level down, none can raise it. A coder who disagrees keeps the billed level with a
  reason, as before; a one-level drop stays with the coder, two levels go to compliance.
- Reports stored before 2026.11.9 have no `risk_from_drugs`; they read with `False`, so the drug rail does not
  apply to them and re-reading such a note gives the same level unless the rebuilt MDM is lower than the
  model's code.
- A code chosen on time with no documented minutes is not checked: the prolonged-time rules already refuse it.
- Failed medical necessity now always routes to compliance, so practices may see more compliance notes; the
  audit prompt names exactly what fails it.
- The gold set gains GS-49 (99309 billed on "continue current medications": 99308) and GS-50 (amlodipine increased,
  metformin continued: 99309 holds), 50 cases in all.
- The screen does not show `detail.billed_code` or `detail.rail` yet; they are recorded with every suggestion.

Amended by [0103](0103-small-items-of-6-december.md): the visit-level card shows `detail.rail` with `detail.model_code` in one line (the last consequence above no longer holds for the rail); `detail.billed_code` on CDI items is still not shown.
