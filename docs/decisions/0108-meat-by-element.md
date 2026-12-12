# 0108 MEAT by element: Monitor, Evaluate, Assess and Treat, each locked to a quote

Date: 2026-12-09

Context: the approved CDI board of the 7 December canvas draws four marks per condition, Monitor, Evaluate,
Assess and Treat. [0104](0104-note-review-in-four-tabs.md) left them out ("Open:") because the diagnoses task
returned only a status and one or two sentences in `meat`, and inventing four answers from the sentence would
be a guess. Bodha never trusts a quote it cannot find in the note ([0078](0078-evidence-locked-visit-levels.md)),
so an element the model claims must come with words the note holds.

## Choice

- **Contract.** `ai.contracts.DiagnosisFinding` gains `meat_elements`, a `MeatElements` with `monitor`,
  `evaluate`, `assess` and `treat`, each a `MeatElement`: `present` (yes or no) and `quote` (one verbatim quote
  from this encounter, empty when no). The field sits before `status`, so the answer states the elements before
  the status that follows from them. Gemini's response schema is built from the contract (`ai.bundle.bundle_schema`),
  so it asks for the four elements with no other change; `meat_elements` is not nullable in the schema and
  defaults to none when parsed. `MeatElement.state` is set by Bodha and left out of the schema, as
  `EmReview.unverified` is. The sentence stays in `meat`: renaming it would have touched every stored reading
  and the finding detail for no gain.
- **Prompt.** `ai/prompts/diagnoses.py` defines the four elements once, for this encounter only, a mention in
  the history, the past medical history or the problem list counting for none: Monitor (signs, symptoms,
  disease progression or regression), Evaluate (test results, examination findings, the response to
  treatment), Assess (the condition assessed today: its status with tests ordered, a discussion, counselling,
  or a documented assessment) and Treat (medications, therapies, referrals or other modalities). The status
  definitions now read in those words: supported and needs specificity need assess and at least one of
  monitor, evaluate or treat; unsupported has no assess or assess alone. `PROMPT_VERSION` 2026.12.2.
- **Evidence-locked.** `ai.review` passes the diagnoses through `ai.evidence.verified_diagnoses` against the
  note text it read (the note, or the model's transcription of a scan), with `core.quotes.NoteQuotes`, the
  matcher the visit level uses. Each element gets a state: `met` (claimed and its quote found), `not_found`
  (claimed, but the quote is empty or not in the note) or `no` (not claimed; any quote is dropped). Without
  note text no element is met. An element read without a check (a report built outside `review_note`) counts as
  `not_found` when claimed (`evidence.meat_states`): a guard fails closed.
- **Shown, not used.** The elements never change a diagnosis's status, action, default choice, reasoning or
  code suggestion, and nothing routes or blocks on them. Re-deriving the status from the elements would let
  one dropped quote remove a code the model judged supported with other evidence, and would move claims
  without a person seeing why; the elements are a reading aid and an audit trail. The quote check decides
  only the mark.
- **Storage.** `services.findings` keeps `detail.meat_elements` (`{monitor: {state, quote}, ...}`) beside
  `detail.meat` on every diagnosis finding that carries the sentence: the billed and documented diagnosis, a
  documented one not billed, and a billed code replaced by a documented sibling. A reading without elements
  stores no key. `suggestions.detail` is JSON, so no migration.
- **CDI tab.** `cdiView.meatRows` reads each element's state and quote (anything else is `unrated`). Once any
  condition of the reading has elements, each condition shows four compact marks under its name, the letter
  and a straight `CheckMark` for met, a `CrossMark` for no, a warn dash for not found and a tertiary dash where
  the condition has none, each an image named "Monitor: met", "Evaluate: not met", "Assess: not found in the
  note" or "Treat: not rated". The condition's name, code and MEAT word become a button (with a chevron) that
  unfolds one line per element: the mark, the element's name, and for met its quote as a `QuoteButton` that
  marks it in the note, for not found "Not found in the note" in the warn colour with the claimed words in
  secondary text, never as a button. The condition-level tick, the MEAT word, the sentence and the evidence
  quotes stay. A reading stored before 2026.12.2 has no elements and looks exactly as before: no marks, no
  button.
- **Other readers.** The audit defense packet names the met elements under each accepted or kept diagnosis
  ("MEAT in the note: Evaluate, Assess") with each element's quote; claimed elements that were not found are
  not listed, as the packet shows only what the note supports. The audit package already carries every
  finding's detail and every reading's report, so it holds the elements as stored. Exports, claims and
  routing do not read them. The provider sees nothing new: the provider's page, My notes and the email are
  built from the request ([0106](0106-whats-missing-for-the-provider.md)), never from a finding's detail.
- **Demo model.** `adapters/demo_answers.py` gives each diagnosis its elements from the note: assess the
  sentence or clause that names the condition, treat the drug decision in it or the next one, evaluate a
  measurement in it, monitor no. The browser journeys therefore see ticks, crosses and an element quote.

## Follows

- Amends [0104](0104-note-review-in-four-tabs.md): its Open item is done, and the CDI tab draws the four
  elements. The API is unchanged (`Finding.detail` is free-form), so the OpenAPI types are unchanged.
- A billed-code edit re-derives findings from the stored report, so the states checked at reading time are
  kept; reading the note again checks them again.
- The gold set is unchanged: it scores claims, and the elements change none.
- Files: `backend/app/ai/contracts.py`, `ai/prompts/diagnoses.py`, `ai/evidence.py`, `ai/review.py`,
  `services/findings.py`, `services/defense_layout.py`, `adapters/demo_answers.py`;
  `frontend/src/features/note-review/cdiView.ts`, `strings.ts`, `components/MeatList.tsx`,
  `components/MeatElements.tsx`; `findings.recordValue` is now the one reader of a stored object in a
  finding's detail (`visitLevel.ts` and `practiceMeasures.ts` each had their own).
- Tests: `backend/tests/ai/test_meat_elements.py` (old readings, each state, no note text, the schema, the
  prompt and its version, `review_note` end to end), `tests/services/test_meat_detail.py` (detail per finding,
  status and action untouched, replaced and added codes, old readings), `tests/api/test_meat_elements_view.py`
  (the note view, and a billed-code edit keeps the states), `tests/api/test_defense_packet.py` (met elements
  named with their quotes, not-found ones left out), `tests/adapters/test_demo_model.py`, and the version in
  `tests/ai/test_evidence.py`, `test_review_bundle.py`, `test_review_payer.py`;
  `frontend/src/features/note-review/__tests__/MeatList.test.tsx`, `CdiTab.test.tsx` (`meatRows` and the tab);
  the journey `coder-review` (the CDI tab's marks, a condition opened to its quote, axe).

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

Each condition is an accordion row: the name, the code, the four marks as tinted tiles and the word (Met, Not
met, Uncertain diagnosis, Not rated) on the row, the marks read aloud inside the row's name ("Monitor: met,")
since a button's children are not separate images; open, the sentence, one line per element and the quotes. A
reading stored before the elements opens to its sentence and quotes. The sentences are also gathered in
"Notes for provider education".
