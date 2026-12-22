# 0120 Note review after the 14 December call: Audit readiness on the Overview, To fix in the provider's order, and purple section headers

Date: 2026-12-14

Amended by [0170](0170-the-approved-designs-of-22-december.md).

Context: on the call of 14 December (00:02:47 to 00:26:52) Dr A K went through note review and asked for six
things. Coders do not go past the first page, so Audit readiness must sit open on the Overview, not behind its
own tab. Why's three decision-making tables should be open, with what the next level needs and the rules
folded. Diagnoses documented but not billed belong with CDI (item 8 of 12 December). Major section headers
should stand apart in dark purple and bold. CDI and To fix should be open. To fix is where the provider's
attention goes, so it should run in the order the provider fixes things (missing from the note, medical
necessity, specificity, findings, notes for the provider, questions), keep the suggested assessment and plan as
teaching, and show the provider's code, the suggestion and the difference beside its heading; the provider's
page should use the same order. Audit readiness should flag a one-line review of systems and an exam of few
systems in a word or two. The canvas of the call (Overview, To fix and CDI boards) draws all of it.

## Choice

- **Audit readiness is a section of the Overview, not a tab.** It follows the note's Comment, open, with
  `id="audit-readiness"`: the score ring with the highest risk, the summary, Required elements, Findings and
  risk areas with their Needs decision dots, then Coding checks and CMS documentation as folded rows. The
  stat-grid summary and its Open button are gone, since everything they summed is now right there. The tab
  row is Overview, CDI and To fix. `?tab=audit`, `tab=risk`, `filter=audit` and `filter=risk` open the
  Overview, scroll to the section and drop the parameter (`reviewView.anchor`, `useAnchor`). Audit rows are
  Overview rows: their highlights show there, "Needs a decision" names them "Audit readiness, below" and
  scrolls to them, and a critical risk colours the Overview's dot bad. They render inside the same keyboard
  region as the other rows (before, the tab sat outside it); `allowed_choices` gives an audit risk only
  `keep`, so `j` and `k` do not stop on it, as before, and reveal and focus reach it like any other row.
- **Why opens Problems, Data and Risk.** Time, "What 99310 needs" and "Rules and alternatives" stay folded.
- **Documented, not billed.** Every code change but the visit level's moves from the Overview's Changes to a
  CDI section of that name (`reviewList` category `documented`), with its Add or Skip decisions, "2 to
  decide", its blocker place "CDI · Documented, not billed", the CDI tab's dot and CDI's `j`/`k` order
  (documented, then the suspected conditions). Changes on the Overview keeps the visit level's change, now an
  open section with its heading. The task named all non-E/M code changes, so a modifier or add-on change sits
  there too, under that heading.
- **The heading accent.** A token `--color-heading-accent`: #3A2470 in light (12.6:1 on white), #B7A4F0 in
  dark (7.76:1 on the surface #1C1C1E, 7.06:1 on the muted panel #242427, 8.61:1 on the page). #B7A4F0 is the
  value the canvas names; it clears 4.5:1 everywhere a header sits. Major headers (Why, Changes, Audit
  readiness, Medical necessity, MEAT, Specificity gaps, Documented not billed, Guidance, Claim checks, For the
  provider to fix and each To fix section) use it, title-3 and bold (`MajorHeading`, `MAJOR_HEADING`);
  subheaders (Required elements, Findings and risk areas, Comment, Suggested assessment and plan) are 15 px
  semibold in the label colour (`SubHeading`); body text is unchanged. DESIGN.md records the exception to
  "purple only on the primary button". Rejected: the action token itself, whose dark value (#7357CC) is 3.2:1
  on the surface and fails for text.
- **CDI is open.** Medical necessity, MEAT, Specificity gaps, Documented not billed, Guidance (a paragraph)
  and Claim checks (Same-day claims, Same day and Billed codes as open rows) carry major headings; Code
  linking, Risk adjustment, Quality measures and Supported codes follow as open rows. Notes for provider
  education and Suggested assessment and plan move to To fix.
- **To fix in the provider's order, one definition per side.** Missing from the note, Medical necessity,
  Specificity, Findings, Notes for the provider, Questions. The server's `fix_items.FIX_ORDER` sorts
  `NoteDetail.fixes`, and with them the ask dialog's prefill, and is published as the enum of the new
  `ProviderFix.section`; the browser's copy is `components/shared/fixOrder` (`FIX_ORDER`, `inFixOrder`), used
  by To fix and the provider page. `fixOrder.test.ts` reads `frontend/openapi.json` and fails when the two
  differ; `test_response_models` checks the published enum. The four fix groups keep their keys; an item's
  section is its group, any other question's section is Questions, and a level request's lines are Missing.
  Bodha's questions, MEAT questions among them, all go under Questions; the canvas drew level questions under
  Missing from the note, which the task did not ask for.
- **To fix sections.** A section with nothing is left out; Medical necessity, when met with nothing to fix,
  shows Met and the standard's note. Notes for the provider holds each condition's MEAT sentence with its code
  and the suggested assessment and plan, "Written by Bodha". Each section header is a toggle with
  `aria-expanded`; a section opens when it scrolls into view (`IntersectionObserver`, `useOpenOnView`) by the
  Disclosure's height transition and stays open, and with Reduce motion (the app's or the system's,
  `prefersReducedMotion`) or no `IntersectionObserver` it is open from the start. Open sections live in the
  note's `SectionsContext` (`to-fix:<section>`), so a keyboard move, Needs a decision or Show in findings opens
  the one that holds its row.
- **The provider's code.** Beside "For the provider to fix": Coded by provider (the billed E/M code, the bad
  text colour when billed higher), Suggested and the estimated difference, and under the code where it came
  from, `note.billed_source`: "From the upload" or "Read from the note"; "none" turns the card into a warn card,
  "No visit code on the upload or in the note" with Add billed code, which opens Billed codes on CDI for
  editing. The Overview hero shows the same caption. An E/M finding with action `add` reads "No billed visit
  code", not "Visit code missing".
- **ROS and exam notes.** Required elements named Review of systems… and Physical exam… (matched without case)
  take a warn note from `detail.documentation`: "ROS minimal · one line" when `ros.minimal`, and "Exam: N
  systems" with " · <system> is vitals only" for each of `exam.vitals_only`. The note never changes the
  line's state, so "8 of 8 required elements" stays true; without `documentation` nothing is added. The
  canvas tints the row and swaps its tick for a dot; the tick stays, because the element is present.
- **The provider's page.** What to fix sorts its lines by section, and the server returns the questions and
  the lines in that order (`provider_missing.ordered_questions`), so the numbered cards follow What to fix.
  Stored requests are not rewritten. The email lists kinds, not items; `MISSING_KINDS` already runs medical
  necessity before diagnosis detail, and a test holds it to the section order.

## Not done

- The queue's stored headline for a note with no billed visit code still says "Visit code missing"
  (`routing.ADDED_HEADLINES`); renaming a stored headline needs a migration like 0049 and belongs with the
  builder who reads the code from the note.
- Notes for the provider stay with the coder; the provider's page does not show the education notes or the
  suggested plan, which the server does not send.

## Follows

- Amends [0112](0112-note-review-after-12-december.md) (the Overview's Audit readiness summary and the
  first-table-open rule, CDI's folded rows, To fix's groups and order) and [0118](0118-review-and-provider-fixes.md)
  (the order of the items in the dialog and on the provider page). [0104](0104-note-review-in-four-tabs.md)'s
  four tabs are three.
- API: `ProviderFix.section` (new, required). `NoteDetail.fixes` and the provider's `questions` come in the
  new order. `NoteHeader.billed_source`, `NoteDetail.documentation` and `NoteDetail.batch` come from the
  builders of 14 December and were added to `schema.ts` by hand until the merged schema is generated. No
  migration.
- A tab label that shortens on a phone keeps the space outside its hidden end, so "Audit readiness" was not
  read as "Auditreadiness"; no note review tab shortens now.
- Tests: `frontend/src/components/shared/__tests__/fixOrder.test.ts`,
  `features/note-review/__tests__/AuditSection.test.tsx`, `FixLayout.test.tsx`, `FixSection.test.tsx`,
  `reviewTabs.test.ts`, `reviewList.test.ts`, `DecisionNeeded.test.tsx`, `CdiTab.test.tsx`, `VisitWhy.test.tsx`,
  `OverviewHero.test.tsx`, `features/respond/__tests__/fixes.test.tsx`; `backend/tests/services/test_fix_items.py`,
  `test_provider_missing.py`, `tests/api/test_fix_items_view.py`, `test_response_models.py`; the journeys
  `coder-review` and `ask-provider` and the sweep's Audit readiness link.

## Amended 2026-12-15

The owner asked for Audit readiness in both places: its own tab again, between CDI and To fix, and the open section at the end of the Overview. Both show the same component (`AuditSection`, `alone` on the tab), and its decisions can be made on either. `?tab=audit` and old `risk` links now open the tab, so the Overview anchor and its scroll hook (`useAnchor`) are gone. The tab carries the audit items that hold approval in its dot, in the bad tone while a critical risk holds the note, and "Needs a decision" still points to the Overview section.

The owner also asked for MEAT in both places: it stays on CDI, and the To fix tab's Questions section now opens with the same MEAT rows (`MeatAmongQuestions`, sharing `MeatConditions` with CDI's `MeatList`) above Bodha's questions, where the 14 December call put MEAT questions. Questions shows when a note has MEAT rows even with no question, and To fix lists its sections then.

The ROS and exam notes follow the measures as amended in [0121](0121-billed-code-from-the-note-and-documentation-measures.md#the-ros-and-exam-measures): "ROS minimal · 0 systems" (or "· 1 system") when `ros.minimal` (the review of systems names one system or none), and "Exam: N systems" only when `exam.minimal` (one or two systems); a vitals-only note shows on its own beside a fuller exam, and a fuller exam, an exam that names no system, or a section Bodha did not find adds nothing.

A review of the merged screens found that the Documented, not billed move hid billed-code changes from the
Overview, and that the provider's addendum could read in another order than What to fix.

- **Changes holds every change to a billed code.** Only an addition with no billed code (a diagnosis or an
  add-on code the note documents and the claim does not bill) goes to CDI's Documented, not billed. A billed
  code to remove or replace, a modifier, a billed code Bodha could not confirm and the `note_code` finding
  (the visit code the note states when the claim bills another) stay in the Overview's Changes beside the
  visit level, in the Overview's `j`/`k` order. The task's "all non-E/M code changes" meant codes found in the
  note, not changes to what was billed; reading it as every change let a removal or a mismatch be approved
  from a tab nobody had opened.
- **Needs a decision counts what approval would apply unseen.** Its rows and the tab dots are the rows that
  need a decision (`reviewList.needsDecision`): those that block approval and, while the note is `ready`,
  each code change with a choice nobody has decided. Approval records no decision for a default, so the
  undecided rows are not counted once the note is settled. Approval itself is unchanged; the card asks, it
  does not hold.
- **An unconfirmed billed code lives in Billed codes.** Only editing the billed codes clears it, so its row in
  Needs a decision reads "CDI · Billed codes" and opens and focuses Billed codes on CDI, not the Changes row.
  The visit level's own unconfirmed state is decided in Changes as before.
- **The provider's addendum follows What to fix.** The draft's preview and the signed addendum run their
  lines through `provider_missing.ordered_questions`, as the page's lines and cards already did, so a request
  sent out of order reads in To fix's order everywhere. Each To fix group has its own kind, taken from the
  item's `fix_group`, never guessed from its words: `missing` (Missing from the note) and `finding` (Points to
  review in the email, Point to review on the page) join `medical_necessity` and `diagnosis`, and
  `MISSING_KINDS` runs visit level, missing, medical necessity, diagnosis, finding, other. API: the enums of
  `MissingKind.kind` and `ProviderFix.kind` gain `missing` and `finding`, published from `MISSING_KINDS`; no
  migration, and stored requests are not rewritten.
- **Reveal opens To fix before it scrolls.** Needs a decision and Show in findings open every To fix section
  (`fixSections.sectionsToOpen`) before they scroll, and the scroll waits for any section still running its
  height transition (`useFindingFocus.revealOnceOpen`, `document.getAnimations`), so open-on-scroll cannot move
  the row away. No timer: a person who scrolls meanwhile is not pulled back later.
- **Phones and headings.** Audit readiness at the end of the Overview and each To fix section scroll to 72 px
  below the top below the large breakpoint (`MAJOR_SECTION_SCROLL`), clear of the 56 px top bar. Needs a
  decision is a level-2 heading, so no level-3 heading comes before the tab's first level 2; the rows right
  under a major heading (Claim checks, Specificity gaps, Coding checks and CMS documentation, CDI's MEAT,
  Billed codes and the CDI rows) carry level 3, the rows under Findings and risk areas level 4, and the MEAT
  rows To fix's Questions opens with level 5 under their level-4 MEAT subheading. The look is unchanged.
  Why's tables and rows keep level 4 under their level-2 heading, with level-5 headings inside shared with
  the Why panel; they are left for a later pass.
- Tests: `reviewList.test.ts`, `reviewTabs.test.ts`, `DecisionNeeded.test.tsx`, `UndecidedChanges.test.tsx`,
  `useReveal.test.tsx`, `useFindingFocus.test.tsx`, `ReviewPanel.test.tsx`, `CdiTab.test.tsx`,
  `features/respond/__tests__/fixes.test.tsx`; `backend/tests/services/test_provider_missing.py`,
  `test_provider_mail.py`, `tests/api/test_fix_items_view.py`.

On the call of 15 December Dr A K asked for two more changes to what the provider is asked, and the owner
approved both for To fix, the provider's page and the request alike, so the three keep matching as
decided on 14 December: the Medical necessity item should say what Bodha found weak, and Specificity and
Findings should stop repeating their sentence for each item.

- **What is weak, under Medical necessity.** `FixItem.detail` is the note of the audit's Medical necessity
  standard (the first `cmsCDICompliance` row whose standard names medical necessity), else the No medical
  necessity risk's reasoning: the reading CDI's Medical necessity shows (`cdiView.medicalNecessity`). Only the
  `necessity` item carries it, never a MEAT item. The coder sees it under the sentence on the row, not read in
  the row's name, and first when the row opens. The provider gets it only when `plain_for_provider` allows
  (`FixItem.provider_detail`), else the sentence alone. It is stored on the sent question as `detail`, a record
  of what was sent, and read back through `fix_items.question_detail`, which checks it again, for What to fix
  (`ProviderFix.detail`), the question card (`AddendumQuestion.detail`) and the defense packet's question
  column (`fix_items.asked_words`). The ask dialog shows it under the item's field as its description; it is
  not part of the words the coder edits.
- **One sentence per section.** Specificity reads "Please document any further detail you can confirm about
  these diagnoses:" over each gap's quote, and Findings "Please review and document, if they apply to this
  visit:" over each finding's title. `fix_items.fix_listing(group, text, topic)` gives the sentence and the
  subject only while an item's words are exactly the sentence Bodha wrote for that subject (`GAP_TEXT`,
  `FINDING_TEXT`). It is the one rule behind `FixItem.listing`, `ProviderFix.listing` and
  `AddendumQuestion.listing`, so it reads stored requests as they are: an item sent in Bodha's words is listed
  whenever it was sent, and one edited in the dialog, or a gap whose quote cannot be shown (`GAP_PLAIN`), keeps
  its own words. Listed items come first in their section (`fix_items` and `provider_missing.ordered_questions`
  sort on it after the section), and the browser groups items in a row that share a sentence
  (`components/shared/fixListing`, `fixRuns`) on To fix, What to fix and the question cards, so the sentence is
  said once. One item is the sentence over a one-item list, on all three.
- **What does not change.** Item keys, `text`, `topic`, `fix_identity`, `written_key` and `asked_keys` are as
  before, and each item is still its own stored question with its own `fix_key`, answer and Asked record:
  grouping is presentation only, so nothing already sent comes back. Each item keeps its own Leave out toggle,
  named by its whole sentence; the ask dialog keeps one field per item with its whole sentence; the coder's Sent
  to the provider list and the defense packet keep each question's own words. The addendum preview and the
  signed addendum stay one "subject: answer" line per answer, built only from the provider's answers, so
  neither a section's sentence nor what Bodha found weak goes into the note. The email still lists kinds.
- Rejected: one written question per section (it would change the keys and lose each item's answer and Asked
  record), and storing the section's sentence on each question (the rule reads the stored words, so requests
  already sent read the same way with nothing stored twice).
- API: `FixListing` (`lead`, `label`) is new; `FixItem` gains `detail`, `provider_detail` and `listing`,
  `ProviderFix` gains `detail` and `listing`, and `AddendumQuestion` gains `detail` and `listing`, left out when
  absent; all are optional. `FixItem` and `FixListing` live in `api/responses/fixes.py`. No migration.
- Tests: `backend/tests/services/test_fix_wording.py`, `test_provider_missing.py`, `tests/api/test_fix_items_view.py`;
  `frontend/src/components/shared/__tests__/fixListing.test.ts`, `features/note-review/__tests__/FixListing.test.tsx`,
  `askRequest.test.ts`, `AskProviderDialog.test.tsx`, `features/respond/__tests__/fixes.test.tsx`,
  `QuestionList.test.tsx`; the journeys `ask-provider` and `provider-account` and the demo `provider-dashboard`.
