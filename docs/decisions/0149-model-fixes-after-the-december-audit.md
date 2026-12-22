# 0149 Model reads, page reading and model spend after the December audit

Date: 2026-12-17

## Context

The audit of 17 December found that Bodha's own regular expressions still judged note content in two places, that
long scans could not be read, that the quotes from scanned pages were checked against text the model wrote, and
that model spend was missed in several places. The owner's rule for note content is "add Gemini, validate with
regex": Gemini finds the statement and returns the exact words it rests on, and Bodha accepts it only when the note
holds those words in the expected form. This record amends [0083](0083-copied-text-across-notes.md),
[0096](0096-highlights-on-scanned-pdfs.md), [0117](0117-engine-fixes-after-review.md),
[0128](0128-pictures-and-scanned-pages-in-the-read.md) and [0134](0134-rules-answered-by-the-model.md).

## Decision

- **Time statements for copied text.** The passage index fingerprints the total-time statement the current read
  quoted (`em.time_quote` with `em.time_minutes`), only when the note holds the quote and the quote names the
  minutes (`core.passages.time_statements`, `states_minutes`). The search of the whole note for sentences with
  minutes is gone. Each read refreshes the note's passages, so the statement follows the latest read.
- **Modifier AI.** The E/M task returns `principal_physician_quote`, the note's own words that show the billing
  physician is the attending, the admitting physician or the physician of record. `evidence.verified_em` keeps it
  only when the note holds it, and AI is added only for a payer that uses it, a physician billing, and a kept
  quote; otherwise it is a review item. The word match on roles, the first person and the provider's name is gone.
- **Scanned pages, prompt 2026.12.7.** Before the review, Textract reads the pages with a picture and under 100
  characters of text, four at a time for at most 120 seconds (`services.scanned_reads`). Pages it cannot read are
  transcribed by Gemini in their own calls, ten pages a call and three calls at once, and a group whose answer
  cannot be read is asked once more (`ai.transcription`). A note with more than 120 such pages is refused before
  any call. The review then reads that text, so its quotes are checked against words Textract read wherever it
  could, and it no longer returns `extracted_text`, which kept a long scan's transcription inside the review's
  output limit.
- **Diagnosis evidence.** Each diagnosis keeps as `found` the evidence quotes the note holds.
- **CMS quality measures by year.** A visit outside the year of the loaded CMS specifications (2026) is not asked
  the MIPS part; its review carries one note that no CMS specification is loaded for that year.
- **Model replies.** A reply that parses as JSON is read whole; a fenced block is taken only when it wraps the
  whole reply.
- **Email intake place.** A place of service read from a file overrides the intake's configured place only when its
  words were found or it is the provider's own place.
- **Rule checks.** The worker takes each practice's oldest waiting check, practices with fewest checks running
  first, and never starts a check, or keeps its answer, while its practice is closed or blocked. The cost shown
  before a start prices the project's average note text and the questions, with the answer tokens per question of
  the last 200 checks on the same model, else 80 a question plus the thinking budget.
- **Page reading for highlights.** A note whose pages fail to be read rests 10 minutes, then 20, and gets a
  `refused` run on its third failure, while the job goes on with older notes. A pass that stops because Textract is
  unavailable starts the next time after the note it stopped on. The count is held in the worker's memory.
- **Model spend.** HQ spend counts a read or rule check that spent tokens without a finish time on the day it
  started, else the day it was asked for. Evaluation cases read through a metered client, so a case whose second
  read fails keeps the first read's tokens, and each case stores its model, tokens and cost. The spend report
  lists rule drafts and evaluation cases apart (`other_calls`), and the model cost on `/hq/spend` names their
  cost. A stored signature check records its tokens.
- **Codes in provider text.** A refined assessment and plan or a written question naming a U code, such as U07.1,
  is held back like any other code; the insulin strengths U100 to U500 are not codes.

## Consequences

- Every read of a note with scanned pages costs Textract pages ($1.50 per 1,000) before the review, and the
  highlight job reads up to 20 of them again afterwards. When Textract is unavailable or slow, Gemini transcribes
  the pages left, and those pages' quotes are still checked against the model's own transcription.
- A scan takes one transcription call per ten pages before the review, three at a time.
- A report read before 2026.12.7 has no `principal_physician_quote`, so findings built again from it make AI a
  review item. Time statements fingerprinted before this release stay until the note is read again or its
  passages age out after 180 days.
- A worker restart gives every note three new page-reading tries.
- Not done: a Gemini call that times out returns no usage, so its spend is still not recorded; doing so needs a
  count of calls with unknown spend on analyses, file reads and rule checks. Signature checks are not in the HQ
  report: a refused image is not stored, and the stored check has no price.

Code: `backend/app/ai/transcription.py`, `bundle_calls.py`, `review.py`, `evidence.py`, `mips.py`,
`json_text.py`, `signature_check.py`, `prompts/em.py`, `prompts/patient.py`; `backend/app/core/passages.py`;
`backend/app/services/scanned_reads.py`, `scanned_pages.py`, `passage_index.py`, `code_additions.py`,
`section_findings.py`, `email_intake_files.py`, `rule_check_runs.py`, `rule_check_requests.py`,
`evaluation_runs.py`, `expenditure.py`, `written_questions.py`; `backend/app/schedule.py`, `worker.py`.
Tests: `backend/tests/ai/test_review_bundle.py`, `test_evidence.py`, `test_mips_scope.py`, `test_json_text.py`,
`test_signature_check.py`; `backend/tests/services/test_scanned_reads.py`, `test_principal_physician.py`,
`test_email_intake_plan.py`, `test_mips_year_findings.py`; `backend/tests/api/test_copied_text.py`,
`test_scanned_pages.py`, `test_rule_check_runs.py`, `test_expenditure.py`, `test_evaluation_spend.py`,
`test_other_model_spend.py`.

Amended by [0155](0155-intake-waits-and-reads-stop.md) (2026-12-22): the defence packet prints only quotes the note holds.
