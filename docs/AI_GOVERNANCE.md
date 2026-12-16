# AI governance

A practice's compliance committee can adopt this page as the description of how Bodha Assure uses
artificial intelligence. It states what the product does today; the practice fills in the owners and
the review dates.

## Purpose and limits

Bodha Assure uses a large language model to read a visit note and propose a review: the evaluation and
management level with its decision-making or time basis, diagnoses with their status, a verdict on
each billed code, modifiers and add-on codes, documentation gaps with compliant provider questions, an
audit checklist, quality measures and, when switched on, risk-adjustment conditions.

The model proposes; people decide. A claim leaves Bodha only after a person approves it, unless an admin
has switched on earned autonomy for that provider after a passing blind audit (see below); even then one
in ten notes is held for a person. Bodha sends approved claims only to the practice's own clearinghouse,
when the practice sets one up and a biller sends them; nothing goes to a payer directly. The review of one note, step
by step, and where each note goes after it: [ARCHITECTURE.md](ARCHITECTURE.md#how-a-note-flows).

## Controls around the model

| Control | How it works |
|---|---|
| Code validity | Every suggested ICD-10-CM code is checked against the CDC release for the date of service; every procedure code against the CMS physician fee schedule list, the E/M families or the commercial codes Bodha adds to them (99417). A code that fails becomes a review item, never a suggestion. Prolonged time (99417, Medicare's G2212) is suggested only with 99205 or 99215 chosen by documented total time and with the units that time gives, checked by code rather than left to the model; a billed one the review does not support is proposed for removal or unit correction. |
| Payer | The note's payer is recommended, never required. A person can choose it for a batch or a file at upload, an admin can give each provider a usual payer, and the file can name it: the per-file read names one of the practice's payers with the words it read ([0135](decisions/0135-gemini-reads-upload-fields.md)), applied only at 0.8 confidence or more, like provider and date, and only suggested below that. Bodha adds to the encounter context only the payer's plan type (Medicare, Medicare Advantage, Medicaid, commercial or other) and, for Cigna, its family; it adds neither the payer's name nor a member id (the note itself is read as before). With a payer the prompt applies payer rules (Medicare G2212 rather than 99417, telehealth places and modifiers, G2211 through 2026, Medicare Advantage prolonged time and audio-only; 99417 and no Medicare codes for the rest); without one it says the payer is unknown and the steps apply as before. A payer changed after the read never re-reads the note by itself: Read again with this payer is offered when the change alters that guidance. The claim check still flags the payer's rules on the claim ([0059](decisions/0059-payer-known-when-the-note-is-read.md)). |
| Practice measures | A quality measure a practice defines for itself is sent to the model by its key (`PRACTICE #P001`, never a CMS number) with its wording quoted as data in its own block, which the prompt says is never an instruction; the model writes no codes, and the result takes its name and reporting codes from the stored definition. Each edit is a new version and every run records the versions it used. |
| Risk adjustment | HCC categories, hierarchies and scores are computed from the CMS-HCC V28 software files, not by the model. |
| Evidence | Every suggestion carries verbatim quotes from the note; the screen shows whether each quote is found in the note. Every quote the visit level rests on is looked for in the note text the model read (case, spacing, punctuation and line breaks folded); an item whose quote is not found does not count and is listed as not found. The same holds for each diagnosis's Monitor, Evaluate, Assess and Treat: an element counts as met only when its quote is in the note; the elements are shown to the coder and in the defense packet and never change the diagnosis's status or suggestion ([0108](decisions/0108-meat-by-element.md)). Every suggested code carries a Why: the rules it rests on from a fixed citation library (AMA CPT E/M guidelines, ICD-10-CM Official Guidelines, CMS Claims Processing Manual chapter 12, NCCI Policy Manual, MLN006764), its quotes, the alternatives and why they lost, and what documentation would change it ([0079](decisions/0079-visit-level-card-and-why.md)). |
| Provider questions | Questions follow the AHIMA/ACDIS query practice: multiple choice with clinically reasonable options, an "other" option, no mention of payment or risk scores. The provider's own answers become the signed addendum. A visit billed above what the note supports adds fixed, neutral questions about each missing part of the decision making (conditions addressed, data reviewed or ordered, management decisions and the response), never naming a code or a level. |
| Routing | E/M billed two or more levels above the documentation, critical audit risks and flagged notes go to compliance; the person who flagged a note cannot clear it. |
| Visit level rails | The model is told to check the billed visit code, not to repeat it, and returns itemised evidence, not levels: each problem with its category, assessment and plan quotes; each data item; each management decision with the drug, the decision and its effect; the total time with its statement. Bodha computes each element from the AMA MDM table in code and takes 2 of 3, counting conservatively: a problem needs its own assessment and plan (problems without one count together as one Low problem at most); prescription drug management needs a named drug, today's decision and its effect assessed (a bare "continue" is Low); each unique test counts once, a panel once; the facility's nursing notes and MAR are not external notes; staff are an independent historian only when the patient cannot give the history; time counts only as a total-time statement for the date of service. The lowest of the model's code, the verified evidence and the billed-code review's lower verdict is used, and with no verified evidence the level is shown as not confirmed, never taken from the model. A higher level is suggested only with every element verified, never on time alone, with no critical audit risk and one level above the billed code at most; it is kept at the billed code until the coder accepts it, and such a note is never auto-approved ([0067](decisions/0067-billed-level-rails-and-cdi-against-billed-codes.md), [0078](decisions/0078-evidence-locked-visit-levels.md)). |
| Medical necessity | The audit fails medical necessity when the assessment only lists diagnoses, the plan names nothing specific, or the work does not justify the level billed; a failed medical necessity standard always raises the critical "No medical necessity" risk, which sends the note to compliance. |
| Documentation review against the billed codes | The CDI task reads the note together with the billed codes, as Chartmate's review does: a gap or query that bears on a billed code records that code for the coder, and the query never names the code or its level. In a nursing facility, suggested wording never adds items of the facility's nursing care plan. |
| Refined assessment and plan | The CDI task also returns the note's assessment and plan rewritten for specificity and MEAT from the note's own facts, with each missing detail as a bracketed placeholder and never a guess. Bodha drops it when it names an E/M code, a dotted ICD-10-CM code, a dollar amount, reimbursement or a level of service. It is shown to the coder with Copy and is never sent to the provider or written into an addendum, so a query stays non-leading ([0072](decisions/0072-refined-assessment-and-plan-for-the-coder.md)). |
| Human approval | Approval needs a person with an approving role, except notes auto-approved under earned autonomy, which are recorded as Bodha (auto); held claims cannot be approved until the provider answers. |
| Departing from Bodha | A person who turns down a proposed change, keeps a billed code Bodha flagged, or edits the billed codes or diagnosis links by hand chooses a reason (documentation supports the billed code, payer policy, provider's answer, coding guideline, clinical context, or other with a note). A note cannot be approved while such a choice has no reason. Practices cannot turn this off. |
| Level confirmation | When the practice turns it on, an approved visit level that differs from the billed one is sent to the provider, who sees both levels and the evidence and confirms or disagrees with a comment. A disagreement reopens the note; with hold on, the claim cannot be exported until the provider confirms. |
| Record | Every model run (inputs, model, prompt version, tokens, raw reply in storage), every suggestion with its reasoning and evidence, every decision with its reason, code-set revision and note-text revision is kept. Each approval freezes the claim with its decisions, approver, model, prompt version and document checksum; exports use that frozen claim and keep the exact file with its checksum. Provider statements keep the wording they accepted and the text they were shown; review comments are kept even when removed from view. Access to patient information is logged, and a per-note audit package with a checksum manifest can be handed to an auditor. |
| Failure | A read that fails is marked with its reason and retried; it never produces a partial claim. |
| Signature check | A drawn or photographed signature is sent to Gemini alone (no note, no patient details) with a fixed prompt (`SIGNATURE_CHECK_VERSION` in `backend/app/ai/signature_check.py`) that treats the image as data and answers only whether it is one handwritten signature, whether other text or several signatures appear, and named image issues. A signature that fails is refused and not kept; when the check cannot run the person can type their name instead. The verdict, model and check version are stored with the signature. The model never decides whether a record is valid: seals are checked with cryptography. |
| Measured accuracy | Admins or compliance draw random samples of approved notes (40 by default, 150 for a specialty) and assign them to reviewers who did not approve them. Reviewers code each note blind, seeing only its text and PDF. Agreement with Bodha's suggestion and with the final claim is reported per element (E/M exact and its direction, ICD-10 precision, recall and exact set, modifiers) with Wilson 95% intervals, per provider and per note. Bodha's suggestion is rebuilt from the claim as it was uploaded, so a coder's edit of the billed codes is never credited to Bodha. |
| Validation and drift | Approved notes chosen by an admin form an evaluation set. Each evaluation run reads every case twice with the current model and prompt, from the claim as it was billed, with the payer the note had when it was approved and without changing the note, records agreement with the approved claim and between the two reads, and keeps the raw replies. Besides the visit code, diagnoses and modifiers it scores procedure lines, add-on codes (G2211 and the prolonged time codes), units and place of service, each on the cases it applies to and with its case count. A run whose E/M, ICD-10 F1 or modifier agreement is more than five points below the previous run is marked dropped. The mix of suggested E/M levels in the last 30 days is compared with the 90 days before (chi-square, p below 0.05 marked shifted). |
| Earned autonomy | Auto-approval is off for every provider. An admin can switch it on only when the provider's latest completed blind audit has at least 30 of their notes, the Wilson 95% lower bound of E/M exact agreement is at least 90% (which takes at least 35 agreeing notes, hence the 40-note default audit) and Bodha coded higher than the auditor on at most 5%; the check is repeated for every note. Only notes Bodha found to match, with no questions, flags, compliance history, review items, a suggested higher visit level, billed codes a person edited or a billed visit code Bodha read from the note's text (which a person confirms, and which is never sampled in a round either, [0121](decisions/0121-billed-code-from-the-note-and-documentation-measures.md)), are approved as Bodha (auto) with reason auto in the record, and one in ten of them is held for a person. |

## Model and change control

| Item | Value |
|---|---|
| Model | Google Gemini, `GEMINI_MODEL` (default `gemini-3.8-flash`) |
| Upload fields | One call per uploaded file on `FILE_READ_MODEL` (default the flash model, thinking budget 0, 20 s, no retries) reads provider, date of service, place, patient, payor and billed codes, each with its exact words. Plain checks keep a value only when it is in the practice's lists, a real past date or a catalogue CPT code, and only quoted values reach the confidence that fills a row without Check. Answers and spend are kept in `file_reads` by file digest ([0135](decisions/0135-gemini-reads-upload-fields.md)) |
| Generation settings | `GEMINI_TEMPERATURE` (0), `GEMINI_SEED` (20261213), `GEMINI_THINKING_BUDGET` (8192 tokens) and `GEMINI_MAX_OUTPUT_TOKENS` (65536), kept with every call of every run; an evaluation run counts the calls whose schema was refused and that were answered without it (`schema_fallbacks`) ([0117](decisions/0117-engine-fixes-after-review.md)) |
| Platform for patient data | Vertex AI under the customer's Google Cloud business associate agreement (`GEMINI_BACKEND=vertex`); the Gemini Developer API is for synthetic data only. The production deployment runs the Developer API today (`GEMINI_BACKEND=developer`, [DEPLOY.md](DEPLOY.md#what-opentofu-builds-today)) |
| Prompt version | `PROMPT_VERSION` in `backend/app/ai/review.py`, stored on every analysis; 2026.11.8 added the payer to the encounter context and the payer rules ([0059](decisions/0059-payer-known-when-the-note-is-read.md)); 2026.11.9 checks the billed visit level, names managed drugs, tightens medical necessity and reads the CDI task against the billed codes ([0067](decisions/0067-billed-level-rails-and-cdi-against-billed-codes.md)); 2026.11.10 asks the CDI task for a refined assessment and plan ([0072](decisions/0072-refined-assessment-and-plan-for-the-coder.md)); 2026.11.11 gives every read the practice's coding and documentation rules, asks the billed-code review for listed codes the note supports but the claim does not bill, and tells every task to ignore reviewer commentary pasted into a note ([0075](decisions/0075-practice-rules-reach-the-engine.md)); 2026.12.1 asks the E/M task for itemised, quoted evidence with data definitions, makes the billed-code review judge the visit code on its own, and requires an assessment plus monitoring, evaluation or treatment for a supported diagnosis ([0078](decisions/0078-evidence-locked-visit-levels.md)); 2026.12.2 asks for each diagnosis's Monitor, Evaluate, Assess and Treat, each with one quote from this encounter ([0108](decisions/0108-meat-by-element.md)); 2026.12.3 sends the MDM table with the CPT column names and the practice's rows, asks for every condition the assessment and plan address (and every supported diagnosis) as a problem, counts a problem the assessment evaluates without a plan line, names each drug as the note writes it, brand or generic, tells the audit never to state a level of its own or say upcoding, and gives the E/M, audit and CDI tasks the long-term care documentation guidance ([0110](decisions/0110-visit-level-fixes-of-12-december.md)); 2026.12.4 sends whether the visit type came from the billed code (then confirmed from the note), never quotes a problem-list line as an assessment, counts multiple morbidities only as a problem for three different conditions each with its own active change, puts the coders' Low rows and the wound row behind the practice's setting, states the AI modifier's conditions in the general rules, and runs every call at temperature 0 with a fixed seed, thinking budget and output cap ([0117](decisions/0117-engine-fixes-after-review.md)); 2026.12.5 tells every read with a PDF to read handwriting and pictures, takes words in a picture as documentation and never a code from what a picture only shows, transcribes handwriting and words in pictures in a scan, and has the model transcribe the scanned pages of a note with a text layer under `[Page N]` markers so its quotes can come from them ([0128](decisions/0128-pictures-and-scanned-pages-in-the-read.md)); 2026.12.6 asks the audit for the review of systems and the exam (organ systems from a fixed list, written system by system, minimal, vital signs only) and, for a note of a bulk audit with approved questions, a `ruleChecks` answer to each with a quote; a rule check of a note already read uses its own `RULE_CHECK_PROMPT_VERSION` 2026.12.1 ([0134](decisions/0134-rules-answered-by-the-model.md)), and asks the audit part whether the note was drafted in a public AI chatbot, `outsideAiTool` with the words that show it ([0135](decisions/0135-gemini-reads-upload-fields.md)); 2026.12.7 gives the E/M task the CPT 2023 nursing facility times and the 99418 start with 99306 for a date of service before 2024 ([0141](decisions/0141-code-sets-and-claim-lines.md)) |
| Change process | Prompt and model changes are code changes reviewed through pull requests, recorded in `docs/decisions/`, tested on GitHub Actions, and visible per note in the analysis history |

## Synthetic gold set

Bodha keeps a fixed set of 63 synthetic visit notes for measuring accuracy release over release
(`tools/gold_set/`, [0049](decisions/0049-synthetic-gold-set.md)). The notes are fictional (Synthetic
Patient 01 to 63, invented practice, facility and providers) and cover office new and established
visits, initial and subsequent nursing facility visits, audio-video and audio-only telehealth, visits
set by decision-making and by time, G2211, prolonged time, modifier 25 with minor procedures, and
diagnosis specificity, combination codes, laterality and 7th characters. Each was uploaded with a claim
as a practice might bill it: 25 correct, 24 one level too high, 11 one level too low, 2 two levels too
high and 1 with a visit that is not separately billable. GS-49 and GS-50 were added with prompt 2026.11.9: a
subsequent nursing facility visit billed 99309 whose plan says only "continue current medications" (99308),
and one whose plan names an amlodipine increase (99309 holds). GS-51 to GS-60 were added with prompt 2026.12.1, all subsequent nursing facility visits: a bare continue order (99308), two one-line stable problems without plans, nursing notes reviewed, tests ordered and reviewed the same day, a raise with full evidence, a second stable problem the assessment evaluates without a plan line (99309 since prompt 2026.12.3, [0110](decisions/0110-visit-level-fixes-of-12-december.md)), depression listed only as stable (not coded), a total-time statement that sets the level, a staff history while the patient can give it, and a metabolic panel read as one test.

| Item | How it works |
|---|---|
| Expected answers | Written by construction under the 2021 and later AMA E/M guidelines and the 2023 nursing facility rules, with a rationale for every code and modifier. A validator checks each against the ICD-10-CM release for the date of service, Bodha's code list, the NCCI edits and Bodha's Medicare rules, and rebuilds each visit level from the documented decision-making elements and time. |
| Loading | A script lists one payer per plan type in a dedicated evaluation practice under the name each PDF prints as its coverage, uploads each note through the public API with its payer, waits for Bodha's review, records the expected claim as the coder's decision with the override reason "coding guideline", approves it and marks it as an evaluation case. It can be re-run safely. |
| Measuring | A normal evaluation run reads every case twice with the current model and prompt; a report script writes the agreement by element with 95% intervals, by group, and lists every disagreement. |
| Limits | Procedure lines, add-on codes, units and place of service are scored only on the cases they apply to (few in this set, so their intervals are wide), and Bodha never changes the place of service. Run-to-run consistency covers the visit code, diagnoses and modifiers only. Notes whose right outcome is a provider query are not in the set, because a run cannot score a query. Bodha's suggested claim cannot remove a visit code or a modifier, so one case can only disagree; results are shown with and without it. 63 notes give wide intervals: one case moves a rate by under two points. |
| Status | **Provisional.** No certified coder has checked the expected answers yet. Numbers from this set are provisional until one does and the review is recorded. |

### First run, 2026-11-28 (provisional)

Run b473489a in production, gemini-3.8-flash, prompt 2026.11.8: 48 cases, 46 scored. Two reads (GS-26 and GS-41) timed out at the model after retries and did not score.

| Element | Agreement | 95% interval | Cases |
|---|---|---|---|
| Visit code exact | 100% | 92.3% to 100% | 46 / 46 |
| Visit code higher or lower than expected | 0% each | 0% to 7.7% | 0 / 46 |
| ICD-10-CM precision | 100% | 100% to 100% | 76 / 76 codes |
| ICD-10-CM recall | 97.4% | 93.8% to 100% | 76 / 78 codes |
| ICD-10-CM exact set | 95.7% | 85.5% to 98.8% | 44 / 46 |
| Modifiers exact | 100% | 92.3% to 100% | 46 / 46 |
| Procedure lines, add-ons, units | 100% | wide (3, 12 and 15 cases) | all |
| Two reads agree on every element | 95.7% | 85.5% to 98.8% | 44 / 46 |

The two diagnosis misses were codes the expected answer adds beyond what was billed: Z79.84 (long-term oral
hypoglycemics, GS-11) and E78.5 (hyperlipidemia, GS-17). These notes were written to meet each level
unambiguously, so the run measures the reading on clean documentation; real notes are less tidy, and the
figures should not be quoted publicly until a certified coder has checked the expected answers and a
sample of real, de-identified notes has been measured the same way.

## Data handling

Patient information is sent to the model only to review the note it came from. Documents are stored
encrypted in the practice's object storage under keys without names. Messages to providers and staff
contain no patient details. Access tokens are short lived, two-step verification is required for the
roles the practice chooses, and the access log is kept for seven to ten years, never under 2557 days.
Each run keeps the rendered prompt, its SHA-256, the code version, the generation settings and the
document sent, and every failed attempt keeps its error
([0038](decisions/0038-seven-year-retention-and-tamper-evidence.md)).

## Owners and reviews

| Role | Person | Review |
|---|---|---|
| Executive owner |  |  |
| Compliance owner |  |  |
| Coding lead who validates output |  |  |
| Security owner |  |  |

Review this page at least once a year and whenever the model, the prompt version or the routing rules
change.
