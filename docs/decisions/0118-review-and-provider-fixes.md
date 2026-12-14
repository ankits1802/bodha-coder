# 0118 Review and provider fixes: Doesn't apply, Leave out kept on the server, Read again after a prompt change, and the second design pass

Date: 2026-12-13

Context: a review of note review, the provider pages and the shared design pieces after
[0112](0112-note-review-after-12-december.md) and [0115](0115-one-build-for-each-repeated-piece.md) found that a
provider had to type an answer to every item sent, including statements such as "Not found in the note: Provider
signature." and items they disagreed with; that a question compliance sent back took two presses (and two logged
decisions) to include; that To fix kept what was left out in `?leave=`, which a send cleared and which put
diagnosis keys in the address; that more than ten items opened the ask dialog already blocked; that the To fix
counts disagreed; and that some rows, ticks, chevrons and empty lists broke the rules 0115 set. Read again was
offered only after a payer change, so a note read before a prompt change could not be read again with it.

## Choice

### The provider: Doesn't apply

- **A written or fix question takes "Doesn't apply".** `query_options.NOT_APPLICABLE` is offered for every
  question whose key is written (`answer_options.answer_options`), on requests already sent as well as new ones,
  so the stored request is not rewritten. Bodha's own questions keep their choices (they already have No and
  Clinically undetermined). The answer needs no words and keeps an optional reason ("Reason, optional").
- **It adds no addendum line.** `addendum_text` drops it as it drops an empty choice. It is stored like every
  answer: in the draft as it is given, and in `AddendumRequest.answers` when signed, never overwritten. It counts
  as not agreed in the query figures.
- **Signing needs each item answered or marked Doesn't apply.** When every answer of a request is Doesn't apply the
  provider still signs the attestation; nothing is added to the note, no new note text is written and the note is
  not read again (`provider_signing._sign_one`), `addendum_text` stays empty and the page says "Nothing is added to
  the note."; My notes does not list the request under Waiting, since nothing is being read again. Rejected: refusing such a request (it would make the provider invent words) and an empty addendum
  revision (a revision that says nothing).
- **The page.** An open question shows a "Doesn't apply" checkbox above its answer field; ticked, the field becomes
  "Reason, optional". Questions · N to answer counts it as answered.

### Items to fix: worded as requests, keyed, and left out on the server

- **Requests, not statements.** `fix_items` words every item as a request: an audit finding "Please review and
  document, if it applies to this visit: <title>."; a missing element "Please document the <element> if it applies
  to this visit." (lower-cased unless the name is an acronym); gaps, MEAT and medical necessity keep their 0112
  wording. Each item carries a `topic` (the finding's title, the element, the condition, the quoted words), which
  labels its addendum line instead of the topic `addendum_text` would cut from the request. The word screen
  (`written_questions.plain_for_provider`) is unchanged and still drops anything naming a code, money, a level,
  billing or an audit.
- **Each item keeps its key through the send.** The dialog sends an item as `{text, quote?, fix_key}` on
  `AskBody.written`; the server checks the key against the note's current items, stores `fix_key`, `fix_group` and
  the item's topic on the question, and keys it as asked by `fix:<key>` (`fix_items.fix_identity`, cut to 80
  characters with a digest when longer) as well as by its words. So an item sent in edited words is Asked, the
  same item is never asked twice in any words (`refuse_repeat_queries`), and `provider_missing.question_kind`
  takes the kind from the item's group. An item asked before this change in its old words ("Not found in the
  note: Provider signature.", an audit finding's bare title) still counts as asked (`FixItem.asked_keys`).
- **Leave out is a decision on the server.** `PUT /api/notes/{id}/fixes` `{key, left_out}` records a `Decision`
  with `suggestion_key` `fix:<key>` and choice `skip` (left out) or `ask` (included back), append-only like every
  decision; pointer decisions already use the same table with their own prefix. `NoteDetail.fixes[].left_out` is
  the latest. An item removed from the ask dialog is recorded as left out in the same request (`AskBody.left_out`)
  and an item cannot be both sent and left out. Once asked, an item cannot be left out (409). `?leave=` is gone, so
  no diagnosis key is in the address. No migration: the `decisions` table already takes any key up to 80
  characters and the choices `ask` and `skip`.
- **Counts agree.** To fix reads "N of M included": M is every item the tab lists (the tab's count), N the
  questions with Ask and the items not left out, an asked item counting as included. Ask for addendum · N on the
  tab and the claim bar counts what the dialog will open with: the questions not yet sent and at most ten items
  (`fixChoices.askCount`).
- **At most ten items prefilled.** The dialog opens with the first ten included items, says "2 more items to fix
  wait for the next request", and Send is never blocked on open. The warning for too many reads "Send at most 10
  written questions and items to fix at a time".

### To fix and note review

- **A question compliance sent back** shows Include and Leave out until it is decided; one press records one
  decision and moves to the next question. A billed diagnosis question left out shows "Keep E11.9" again beside
  its pressed toggle (or alone when the row cannot be changed). Leave out moves the current row to the next
  question again (`onPicked`), unless the choice needs an override reason.
- **No row opens to nothing.** A missing element opens to its required-element line (a cross, the element and its
  deficiency); a MEAT condition with no sentence, marks or quotes opens to "No further detail".
- **Names read once.** A specificity gap's rationale line is hidden from its row's name (it is in full inside), and
  a MEAT element line says its state once: the hidden state is kept only for a met element whose text is its quote.
- **A backend released before or after.** `noteFixes` reads a missing `fixes` as none, a missing `left_out` as
  included, and the provider's What to fix a missing `fixes` as empty.

### Read again after a prompt change

- `NoteDetail.analysis.outdated` is true when the note's current reading carries a prompt version older than the
  live one (`reading_versions.is_outdated`, versions compared as numbers, `2026.12.10` after `2026.12.3`; a version
  that is not numbers, such as the tests' "test", is never outdated). Read again is offered for it as for a payer
  change, to the same roles (`readAgain` is still `retry` on a ready note); its button reads "Read again" (the payer
  one keeps "Read again with this payor"). The retry route reads again with reason `prompt` and logs "read again
  with the current prompt". A payer change wins when both apply.

### Demo model and seed

- The demo model gives a questioned note (`cdi_query`) one specificity gap, quoting the note's own clause for its
  last diagnosis, and one audit finding, "Reason for the follow-up interval not stated"; other outcomes are
  unchanged (`adapters/demo_answers.py`, two small additive parts). The e2e seed's `ask_provider` sends the note's
  open items with their keys, so the provider journeys and the recorded demo have a What to fix list.

### The second design pass

- **Ticks** are straight polylines with mitred joins everywhere, the setup step mark, the signed addendum and the
  landing pictures included (square caps where still, butt caps where a tick draws in).
- **Folds** use the shared pieces: `FoldButton` (a row that opens in place, its facts wrapping and the chevron at
  the right edge) for compliance's flagged providers, copied text and patterns; `FoldIconButton` in a last column
  for HQ Spend; `Disclosure` for the intake address and the provider's own note; `FoldChevron` in the claim bar,
  pointing up while folded because the claim opens above the bar. Link rows in HQ's lists and the inbox use
  `LinkRow`, whose focus ring is now drawn inside the row.
- **One panel inset scale**: list rows 18 px either side; panel headers and a table's outer cells 16 px; a card's
  body `Panel inset="card"` 20 by 18 px; a centred confirmation `inset="statement"` 28 by 36 px. Bars and strips
  keep their own heights.
- **One date format**: every short month in three letters, September as Sep ("14 Sep 2026"), in fields and lists,
  matching what the server writes. Typed dates are read as before, "Sept" included.
- **One frame for public pages** (`AuthFrame`): the brand at one height near the top, a `form` width (360 px, the
  brand as the first heading) and a `record` width (640 px, the verify page, whose own title is the first heading),
  one title style, and one expired-link line ("This link has expired.") with its next step as a secondary button.
- **Status words in tables** take `StatusDot size="cell"`, the cell's text size, at table call sites only, because
  some cells carry a smaller second line under the status.
- **The providers table** pins Edit and Remove to its right edge while it scrolls at 1,280 px, as Insights pins
  the provider names at the left; nothing is hidden.
- **Phones**: every tab row scrolls sideways without a scroll bar and brings the chosen tab into view; the claim
  bar has two steady rows, Claim and More, then the two main actions side by side, a long label wrapping inside its
  button.
- **Empty lists and dashes**: auto-assignment with no coders shows the shared empty state and its summary reads "No
  active coders"; suggestions use the shared empty state; Costly notes' empty Last read shows "—"; names in Team
  and Costly notes do not wrap.

### Requested while checking the live screens

- New project and Upload more in Bulk audit show the upload screen's empty state when the practice has no providers:
  Open Practice setup for admins, "No providers yet. Ask an admin to add one." for compliance (`useNoProviders`).
- Help adds folded topics for a note's tabs, Bulk audit and Visit levels; Ask the provider says how Doesn't apply
  works.
- Practice setup counts its steps as done ("0 of 12 done"), the word Today's checklist uses; the numbers measure
  different things and are unchanged.

## Follows

- Amends [0112](0112-note-review-after-12-december.md) (the wording of a finding and a missing element, `?leave=`
  replaced by a stored decision, edited items now Asked, at most ten prefilled), [0106](0106-whats-missing-for-the-provider.md)
  (a written item's kind follows its group; Doesn't apply) and [0115](0115-one-build-for-each-repeated-piece.md)
  (the pieces the first pass missed). [design-review-2026-12-13.md](../design-review-2026-12-13.md) records each row
  flipped and the findings of the second look.
- API: `WrittenBody.fix_key`, `AskBody.left_out`, `PUT /api/notes/{id}/fixes` (`FixChoiceBody`),
  `FixItem.left_out`, `AnalysisView.outdated`; written questions list "Doesn't apply" among their options. No
  migration. Release the backend before the frontend; the frontend reads a missing field as before.
- Backend tests: `tests/services/test_fix_items.py`, `test_addendum_text.py`, `test_provider_missing.py`,
  `test_reading_versions.py`; `tests/api/test_fix_items_view.py`, `test_not_applicable_answers.py`,
  `test_read_again_with_newer_prompt.py`, `test_written_questions.py`; `tests/adapters/test_demo_fix_items.py`.
- Frontend tests: `note-review/__tests__/ReviewTabs.test.tsx`, `fixChoices.test.ts`, `askRequest.test.ts`,
  `AskProviderDialog.test.tsx`, `MeatList.test.tsx`, `permissions.test.ts`, `NoteTools.test.tsx`;
  `respond/__tests__/NotApplicable.test.tsx`; `help/__tests__/HelpScreen.test.tsx`;
  `upload/__tests__/noProviders.test.tsx`; the design pass's `FoldButton.test`, `AuthFrame.test`,
  `calendarFormat.test`, and the class-name checks of `ClaimBar`, `StatGrid`, `LinkRow` and `RemoteView` replaced by
  behaviour. Journeys: `ask-provider` (Leave out kept across a reload, the prefilled dialog, an item answered and
  one marked Doesn't apply), `provider-account` and the recorded `demo/provider-dashboard`.
- Records name a fix decision by its item: History shows the item's words with "Left out of the provider request"
  or "Put back in the provider request", and the defense packet the item's subject (`fix_items.fix_subject`). The
  reading reason `prompt` reads "Read again with the current prompt" in History.
- `PUT /api/notes/{id}/fixes` takes the same guards as asking: a sighted query sender (`blinding.sighted`), not an
  audit note, and on the compliance lane compliance only (`compliance_queries.refuse_query_sender`).
- `SignAllPanel` takes `Panel inset="card"`; What to fix keeps the card's 20 px sides for its rows so their words
  line up with the request's heading. Left for a later pass: Bulk audit's notes table could use `FoldIconButton`.
  After a request answered only Doesn't apply the signed list's heading still reads "Addendum signed"; its panel
  says nothing was added.

Amended by [0119](0119-screenshot-review-fixes.md): the panel inset scale's sides are one 16 px token,
`--spacing-inset`, for a card, a panel header, a stat cell, a table's outer cells and list and folded rows, so a card
is 16 by 18 px; What to fix's rows keep the card's sides, now 16 px.

## Amended by 0120, 2026-12-14

[0120](0120-note-review-14-dec.md) sorts the items to fix in the order To fix shows them (missing from the
note first), so the dialog prefills them in that order, and the provider's page lists What to fix and its
questions in it too.
