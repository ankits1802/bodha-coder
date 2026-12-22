# 0106 What's missing on the provider's page and email, and 99310 supported as 99309 is accept only

Date: 2026-12-09

Amended by [0170](0170-the-approved-designs-of-22-december.md).

Context: the owner approved the provider boards of the 7 December design ("Provider: the note page and the
email"). Providers saw the PDF and each question, but nothing said in one place what the note lacks. The
nursing-facility physicians explained that a stable patient's visit billed 99310 and supported as 99309
cannot become a 99310 by an addendum (99310 needs high decision making: severe instability, extensive data
or high risk), yet the page offered **Add an addendum**. The email said only how many notes wait.

## Choice

- **What's missing, derived on the server.** `services.provider_missing` turns each open request into items
  of four kinds, always in this order: visit level, medical necessity, diagnosis detail, other questions.
  - A level request that lowers the level gives one item per decision-making element (problems, data, risk)
    whose row is Short of the billed level, from the request's own reading (`provider_levels.level_rows`).
    Time is never listed: it is another way to reach a level, not a gap the provider must fill. A lower
    request without a Short row gives one visit-level item with no element; a request to approve a higher
    level gives none.
  - A question is sorted by its key first: `level:<element>` and `level_support` are visit level (with the
    element), `dx:` is diagnosis detail. A model or written question is sorted by what its last sentence asks
    (`addendum_text.topic_of`, so the clinical indicators before it do not count): words of management and
    decision (`MEAT_WORDS`: plan, managed, medication, treatment, decision, monitor, evaluate, assessed,
    response, necessity) make it medical necessity; else words of specificity (`SPECIFICITY_WORDS`: type,
    stage, acuity, laterality, severity, cause, specific, status, controlled, exacerbation, complication)
    diagnosis detail; else other.
  - `by_kind` counts each kind and names each element once; `summed_kinds` adds up several notes.
    `ProviderRequest.missing` carries `kind`, `count` and `elements` for an open request (empty once
    answered), on the link and on My notes alike. Nothing of a question's text, a diagnosis, a code, a
    suggested wording, money or an audit label enters it, so the card holds nothing to paste. The screen
    words it: the elements in plain words ("Results or records you reviewed"), the other kinds as counts
    only ("Assessment and plan for 1 condition", "More detail for 1 diagnosis", "1 question").
  - Rejected: putting each question's own topic on the card (the topic of a `dx:` question is the diagnosis
    name, which reads as wording to copy), and asking the model to label each query's kind (a change to the
    model contract; left as a follow-up).
- **The page.** Each open request starts, under its heading, with What's missing; then (on the link) the
  folded note; then the questions in an accordion, "Questions · 2 to answer" (or "All answered"), folded by
  default with `aria-expanded`, never removed. A level request then shows its rows (signed in) and its form,
  topped by a small ladder of the family's levels from one step below the lower of the two to one step above
  the higher (`LevelChangeView.steps`, `level_changes.level_steps`; empty when the two are not steps of one
  family): the supported level filled, the billed level as a ring (bad text for a lower level, warn for a
  higher one), each named in words, never by colour alone.
- **Accept only for 99310 supported as 99309.** `level_changes.ACCEPT_ONLY_LEVEL_CHANGES` names the pairs of
  billed and supported codes an addendum cannot change, starting with `("99310", "99309")`.
  `offered_answers(direction, change, addendum_used=)` drops **Add an addendum** for them, as it already did
  after one addendum. The stored question's options, `level_change.answers` and `answer_level_change` (which
  now reads the change from the request's snapshot, `_request_change`) all go through it, so an addendum
  answer to such a request is refused (422, "answer accept"). With one answer the form shows no radio and its
  button reads **Accept 99309**. Every other level keeps both choices; a new pair is one line and a test.
- **The email says what's missing, by kind.** The link email (the at-once send, the 09:00 bundle and the
  reminders) and the nudge to a provider who signs in list, before the button, one line per visit day,
  numbered in date order without the date: "Visit 1 · 3 things missing: Visit level · Medical necessity ·
  Diagnosis detail". A kind counted more than once adds its count ("Visit level (2)"); several notes of one
  day read "Visits 2–3"; a day with only a higher level to approve reads "Visit 1 · Visit level to confirm".
  At most ten days are listed, then "3 more visits". The nudge gains "Answer by" and the deadline. No fact
  of a visit is in the email: never a date of service, a patient, a diagnosis, a code, a question or a
  wording (0082's rule stands; the approved design showed the day, which the build leaves out). Texts are
  unchanged.

## Follows

- Amends [0082](0082-provider-requests-that-respect-the-provider.md): the email lists, per visit and without
  its date, the kinds missing; still never a patient, age, date of service, diagnosis or clinical detail.
- Amends [0088](0088-colour-groups-sampling-and-provider-level-steps.md): a lower level named in
  `ACCEPT_ONLY_LEVEL_CHANGES` offers only Accept, and the level is drawn as a ladder.
- Amends [0089](0089-provider-accounts.md): the provider's pages lead with What's missing and fold the
  questions; the link's cards carry `missing` (for a level request, the Short elements by name) while
  `level_rows` stays null there; the nudge carries the deadline and what's missing.
- `provider_levels` now holds `LOWER`, `RAISE` and `stored_direction`, and `level_questions` holds
  `LEVEL_SUPPORT_KEY`, so `provider_missing` (imported by `provider_mail`) needs nothing from
  `level_followups`, which imports `addenda` and, through it, `provider_messages`.
- Staff note review's Questions redesign labels each question with a kind; it should call
  `provider_missing.question_kind`, not a second classifier.
- Not done: kinds labelled by the model, and per-condition wording on the card.

Amended by [0104](0104-note-review-in-four-tabs.md) (its amendment of 9 December): the ladder is the shared
`components/shared/level-ladder/LevelLadder` that note review's Overview draws, so the supported level has a soft
halo, the line between the two draws in, and the billed ring takes the status colour while its words keep the
text colours.

## Amended after review

A review of the change found two faults. Each is fixed as follows.

- **The coder side could still reach 99310.** `level_questions` gave every lowered visit its `level:problems`,
  `level:data` and `level:risk` questions, asked by default, so a visit billed 99310 and supported as 99309 had
  note review ask the provider to document what would support 99310, and an addendum and a new read could
  reach it. `ACCEPT_ONLY_LEVEL_CHANGES` moved to `codes/em.py` with `is_accept_only(billed, supported)`, which
  `level_changes.offered_answers`, `level_questions.level_questions` and `provider_missing.level_items` all
  read: such a visit asks no level question, and its level request lists nothing missing, so the page shows no
  What's missing and the email reads "Visit 1 · Visit level to confirm". A lower level of another pair (99310
  supported as 99308) still asks. To read a request's change without importing `level_changes` (which imports
  `level_followups`, `addenda` and `provider_messages`), `provider_levels` now holds `visit_code`,
  `level_change`, `request_change` and `LevelPair`; `level_followups` lost its own copy of `visit_code`.
- **A question's kind was read from a cut sentence.** `question_kind` read `addendum_text.topic_of`, which
  cuts the sentence at 80 characters, so the words that name the kind could fall off a question with a long
  lead-in. It now reads `addendum_text.asked_sentence` (the whole last sentence without its lead-in;
  `topic_of` is that sentence cut for a label), and checks the words of specificity before the words of
  management: "Please clarify the type of diabetes being treated" asks for diagnosis detail, not medical
  necessity.
- Tests: `backend/tests/services/test_level_questions.py`, `test_level_answers.py`,
  `test_provider_missing.py` (long lead-ins, specificity first, nothing missing for 99310 supported as 99309),
  and `backend/tests/api/test_level_confirmations.py` (no `level:` finding, nothing missing and "Visit level to
  confirm" in the email for a pair named accept only).

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

On the page What to fix replaces What's missing: each open question's own words (the provider answers them
below anyway) with its kind from `question_kind`, and a level request's Short elements as before.
`ProviderRequest.fixes` is what the page reads (`missing` stays one release for the previous build); wording that names a code or money is held back and only its kind
shows. The rejection of a question's words on the card is withdrawn by the owner's 12 December design; the
card still never carries a code, money, an audit label or a coder's comment. The email is unchanged.

## Amended by 0118, 2026-12-13

An item to fix sent from To fix takes its kind from its group (specificity: diagnosis detail; necessity: medical
necessity) before its words are read ([0118](0118-review-and-provider-fixes.md)). A written question also offers
Doesn't apply, which the page counts as answered and which adds no line to the addendum.
