# 0104 Note review in four tabs, side by side, with every detail folded in place

Date: 2026-12-09

Amended by [0170](0170-the-approved-designs-of-22-december.md).

Context: the owner approved a redesign of note review (the design canvas of 7 December: the prototype and
its Overview, CDI, Audit readiness and Questions boards). The screen it replaces put a summary card with the
whole visit-level table above the note ([0079](0079-visit-level-card-and-why.md)), then the note beside one
long findings list with Overview, Questions, Changes, Audit risk, HCC and Guidance filters
([0043](0043-one-findings-list-and-returns.md), [0066](0066-ask-for-addendum-and-questions-first.md)), and the
whole page scrolled as one ([0087](0087-wider-screens-and-quicker-setup.md)): a coder reading the findings lost
their place in the note, and the first screen was a table. The redesign leads with the answer, shows why at a
glance, folds every detail into a row that opens in place, and gives CDI and audit readiness tabs of their own.

## Choice

- **Layout.** The top bar and the patient header stay; the header now carries the note's status dot (the
  summary card's) beside the due dot. Below it the Visit note and the findings sit side by side and fill the
  window above the claim bar; each is its own scroll container and the page does not scroll. Under 1,024 px
  they stack and the page scrolls, as before. The PDF's own region is sized to the note column with container
  query units from note review (`NotePanel`), so the shared PDF viewer is unchanged.
- **Four tabs.** Overview, CDI (the count of specificity gaps and code links), Audit readiness (the compliance
  score) and Questions (the count of questions) in the existing `Tabs` control, with History beside them. A
  tab shows only when it has something or is the one chosen. The tab lives in `?tab=`; old links open on the
  nearest tab (`reviewView.ts`): changes and HCC on Overview, wording and guidance on CDI, audit and risk on
  Audit readiness, questions on Questions, `tab=history` and `?history=1` open the drawer.
- **One source for the ladder.** The Overview draws the visit's code family as a ladder. The family comes
  from `codes/em.py`, the one E/M table: the note detail gains `visit_ladder` (the family's label, every level
  with its decision making, and the four decision-making steps), built by `services.level_card.visit_ladder`
  from the visit finding's suggested code, else its billed code; null without a visit code or for a family of
  one level. Every level of the family is drawn, 99211 and 99281 included. Rejected: a TypeScript copy of the
  families (two tables kept equal by tests) and a ladder of only the billed and suggested codes (no sense of
  distance). The billed code is ringed in the verdict's colour and the suggested code filled; a billed code of
  another family is not on the ladder.
- **Meters from the level rows.** Problems, Data and Risk are drawn from the visit finding's `detail.levels`
  (what the billed level needs, what the note shows, met or short), the same rows the card showed, over the
  steps the ladder carries. Time stays in the Visit level row's table.
- **Details fold, nothing is dropped.** Every section of the earlier list is a `Disclosure` row with a short
  summary: Visit level, Changes, Suggested assessment and plan, Claim checks, Guidance, Risk adjustment,
  Quality measures, Same day, Supported codes, Billed codes. Rows open in place by `grid-template-rows` and are
  inert while folded. A row opens by itself when it holds something that blocks approval (the earlier "Before
  you approve" items: a missing override reason, an item to decide again, a billed code Bodha could not
  confirm, a critical audit risk while compliance holds the note) or a change nobody has decided, and it stays
  open after the decision instead of folding under the person's hands (`openSections.ts` keeps the rows open
  at load and those the person opened or closed). The "Before you approve" group itself is gone: its items sit
  first in the row they belong to. Keyboard navigation, `y`, `n`, `e` and Show in findings open the row they
  reach. Claim checks and Same day load once per row and share the answer between the summary and the body;
  Same day stays hidden while it loads and when the day holds only this note with nothing flagged, as the
  banner did. Accept all supported sits beside the Supported codes row so it works while folded.
- **CDI.** Medical necessity is read from what the reading already stores: the audit's CMS standard whose
  name contains "medical necessity" (as `ai.audit.with_medical_necessity_risk` reads it), and Not met whenever
  a "No medical necessity" risk area is present, which wins over the standard. MEAT shows what each diagnosis
  finding stores and no more: the diagnoses prompt returns a status (`supported` means an assessment at this
  visit and at least one of Monitor, Evaluate or Treat; `needs_specificity` also has MEAT; `unsupported` has
  none; `suspected` is an uncertain diagnosis) and one or two sentences in `meat` naming the elements found or
  missing. So each condition gets a tick, a cross or a dash from its status, and the stored sentence; the
  canvas's four columns of Monitor, Evaluate, Assess and Treat are not drawn, because no per-element answer
  is stored and inventing one from the sentence would be a guess (amended by [0108](0108-meat-by-element.md):
  the reading now returns each element with a quote, and the tab draws them). Specificity gaps are the CDI gap findings by
  priority; code linking the reading's `codeLinkingOpportunities`; a section with nothing is hidden.
- **Audit readiness.** The ring is `overallComplianceScore`, rounded and held to 0 to 100. Beside it the
  highest audit risk with how many, not a "Ready" word: the product has no readiness threshold and this record
  does not invent one. Required elements are ticked or crossed; audit risks and the audit's own findings (moved
  out of the old Guidance group) follow as rows by severity; coding checks and CMS documentation fold.
- **Questions.** Each question is a card with an Ask / Skip toggle: `SegmentedControl` in a new `pill`
  variant with a straight tick and cross, still radios, so `j`, `k`, `y`, `n` and the arrows work as before; a
  billed diagnosis's question keeps Keep and its code as the second choice. Answer choices fold. The requests
  already sent move here. Ask for addendum in the claim bar counts the questions ticked to ask.
- **Shared pieces.** `components/ui/Disclosure` (heading button, `aria-expanded`, `aria-controls`, inert
  body, mounted on first open, no transition under reduced motion), `CrossMark`, and `CheckMark` redrawn as a
  straight polyline with mitred joins, which also straightens the ticks in Select, the menus and the landing,
  as the owner's rule asks everywhere. `Tabs` gains a count and actions beside the tab list. The Why and
  Comment toggles inside findings are `Disclosure` rows too. The motion rule gains two exceptions: the
  disclosure's height and the segments' fill cross-fade.
- **Words.** Suggested code, Billed higher, Billed lower, Level correct, Could not confirm; never "upcoded" or
  "downcoded" on screen (the finding's stored verdict values keep their names).

## Follows

- Amends [0043](0043-one-findings-list-and-returns.md) and [0066](0066-ask-for-addendum-and-questions-first.md)
  (four tabs replace the one list and its filters; questions have their own tab),
  [0079](0079-visit-level-card-and-why.md) (the visit-level card becomes the Overview's hero, ladder and
  meters and the Visit level row), [0087](0087-wider-screens-and-quicker-setup.md) (note review still fills
  the window; the note and the findings now scroll on their own),
  [0090](0090-original-pdf-in-note-review.md) (the PDF's region is as tall as the note column) and
  [0094](0094-owner-calls-of-6-december.md) (the evidence stays on the right, the visit's quotes on the
  Overview).
- The API change is additive (`NoteDetail.visit_ladder`); no migration.
- Open: ticking Monitor, Evaluate, Assess and Treat one by one needs the diagnoses contract to return them:
  a `meat` object on `ai.contracts.DiagnosisFinding` with the four booleans and a quote for each, asked for in
  `ai/prompts/diagnoses.py` under a new prompt version, kept in the finding's detail by
  `services.findings._status_finding`, and read by `cdiView.meatRows`; readings stored before it keep the
  sentence. Amended by [0108](0108-meat-by-element.md): done under prompt 2026.12.2 as `meat_elements` beside
  the `meat` sentence, each element locked to a quote found in the note.
- Tests: `backend/tests/services/test_visit_ladder.py`, `backend/tests/api/test_visit_ladder_view.py`;
  `frontend/src/components/ui/__tests__/Disclosure.test.tsx`, `SegmentedControl.test.tsx`, `Tabs.test.tsx`;
  `features/note-review/__tests__/reviewList.test.ts`, `reviewTabs.test.ts`, `ReviewPanel.test.tsx`,
  `ReviewTabs.test.tsx`, `OverviewHero.test.tsx`, `VisitSection.test.tsx`, `CdiTab.test.tsx`,
  `AuditTab.test.tsx`, `AuditRow.test.tsx`; `components/shared/claim-checks/__tests__/ClaimChecksPanel.test.tsx`,
  `day-checks/__tests__/DayBannerView.test.tsx`; the journeys `coder-review` (each tab passes axe),
  `ask-provider` and `compliance-ask` (the requests are on Questions).

## Amended 2026-12-09: blockers on the Overview, the phone claim bar and one ladder

A review of the built screen found five gaps; each is closed as follows.

- **What holds approval shows on the Overview.** An item to decide again on Questions, or a critical audit
  risk while compliance holds the note, showed only on its own tab, so the Overview gave no warning before
  Approve. The Overview now opens with "Needs a decision" (a warn dot and a bordered card) listing every item
  `reviewList.isBlocking` marks (a missing override reason, an item to decide again, a billed code Bodha could
  not confirm, a critical audit risk while compliance holds the note), in tab order: those in Details first
  (Changes, Risk adjustment), then Audit readiness, then Questions. Each is a button, "Stage of the kidney
  disease · Questions", that opens the tab and the row that hold it and focuses the item
  (`reviewTabs.blockers`, `useReveal`, which waits for the tab to show before it focuses). An undecided change
  that blocks nothing is not listed; its row still opens with Needs decision. Each tab holding one carries a
  small warn dot, and its name says so ("Questions 3, 1 needs a decision"), through `Tabs`' new `attention`.
- **The claim bar on a phone is one row.** Below 640 px the bar holds Claim (a disclosure with a chevron,
  `aria-expanded`), a More menu, and the two main actions side by side: Approve and Ask for addendum for a
  coder, Keep and Confirm for compliance. Flag for compliance, and compliance's Ask for addendum, move into
  More. The claim's codes, the estimate and the line about asking the provider unfold above the row from
  Claim. With Bodha's questions open the secondary reads Approve on a phone and keeps "Approve without asking"
  as its name; key hints are hidden there and every shortcut still works. Under 380 px Claim shows only its
  chevron. Wide screens are unchanged. Rejected: three stacked buttons (a quarter of the screen) and
  truncated labels.
- **One level ladder.** Note review's ladder and the provider page's were two drawings of one idea. Both now
  use `components/shared/level-ladder/LevelLadder` (the family's codes, the billed code, the suggested or
  supported code, the billed ring's tone, the list's name and the words for each mark). The provider page
  therefore gets the soft halo and the ink line that draws in, and its billed ring takes the status colour
  (bad for a lower level, warn for a higher one) while its words keep the text colours. The provider form
  draws no ladder when either code is not among the steps, as before.
- **Names keep their spaces.** A button labelled with text and a second span lost the space between them in
  its name ("Questions· 1 to answer", "Audit readiness94", "Visit levelBilled higher"). Every such label
  (`Disclosure` rows and so `DetailRow`, the Needs decision aside, the audit and gap row titles, `CodeChange`,
  the counts in `Tabs` and `SegmentedControl`) now puts a JSX space between the parts, the dot inside the
  second span; inside a flex row the space takes no room.
- **The target step reads as a target.** The step the billed level needs was a 1.5 px red outline on a 6 px
  bar, which read as a double line. While the note falls short it is now tinted with the bad colour at a
  third and closed by a short red goal line at its end, in both themes; met steps and filled steps are as
  before.
- Tests: `components/shared/level-ladder/__tests__/LevelLadder.test.tsx`,
  `features/note-review/__tests__/DecisionNeeded.test.tsx`, `ClaimBar.test.tsx`, `reviewTabs.test.ts`,
  `OverviewHero.test.tsx`, `ReviewTabs.test.tsx`; `components/ui/__tests__/Tabs.test.tsx`,
  `Disclosure.test.tsx`, `SegmentedControl.test.tsx`.

## Amended after review

- **The ladder is the billed code's family.** The note detail's `visit_ladder` took the suggested code, else the
  billed code, so a suggestion with no family (a deleted code, a 98xxx telehealth code) left no ladder although
  the billed code had one, and an unconfirmed or cross-family suggestion drew the suggestion's family with the
  billed code nowhere on it. It is now `level_card.visit_ladder_for(billed, suggested)`: the billed code's
  ladder, else the suggested code's (no billed visit code, a billed code outside the table, or a family of one
  level such as 99291). This is the rule asked for (the billed code's family when the suggestion has none, when
  the finding is unconfirmed and when the families differ), stated once: when both codes share a family the
  ladder is the same either way. So the billed code is always on the ladder when it has one, and "a billed code
  of another family is not on the ladder" above becomes "a suggested code of another family is not on the
  ladder"; the screen is unchanged.
- Tests: `backend/tests/services/test_visit_ladder.py` and `backend/tests/api/test_visit_ladder_view.py`
  (billed 99215 with 99309 suggested keeps the office ladder).

## Amended 2026-12-09: the same visit needs a decision

[0109](0109-same-visit-duplicates.md) adds a fifth item that holds approval, and it is not a finding: another read
note of the same provider, date of service and patient. "Needs a decision" lists each such note first, as "Same
visit as scan-0042.pdf" with the file name a link to that note and Separate visits (secondary, small) for those
who can approve or confirm the note, which asks for a reason in a dialog and shows the note the server answers.
The card shows while any item or same visit holds approval, and the Overview tab's "needs a decision" count
includes the same visits (`reviewTabs.tabItems`, `NoteDetail.same_visits`). `reviewList.isBlocking` is unchanged:
it judges findings, and the server's approval refusal is the guard for both.

## Amended 2026-12-09: a held note says so, risk items in words, a frosted top bar

Screenshots of the merged screen found three small gaps.

- **A note with compliance says so.** A coder or admin opening a note that compliance holds has no action on
  it, so the claim bar showed no buttons and no reason. It now reads "With compliance" there; compliance, who
  decide it, see their own Keep and Confirm instead.
- **Risk items read in words.** A risk item with no drug named was labelled by its kind, so the visit level's
  Risk cell could read "sdoh_limiting" or "hospitalization". Each kind now has words from the 2021 E/M risk
  table (`codes/mdm.RISK_KIND_LABELS`, one entry per kind, checked by a test). Readings made before keep the
  labels they were stored with.
- **The top bar is frosted.** On a phone the whole page scrolls under the note's top bar, and its 95% fill let
  the text below show through. It now blurs what passes under it, as the claim bar does.

## Amended 2026-12-13 by [0110](0110-visit-level-fixes-of-12-december.md)

- The words rule reaches the audit: audit text on Audit readiness and in the audit rows reads "billed higher" or
  "billed lower", never "upcoding" or "downcoding", and never states a visit level other than Bodha's.
- The three elements are named as the CPT table's columns ("Number and Complexity of Problems Addressed", "Amount
  and/or Complexity of Data to be Reviewed and Analyzed", "Risk of Complications and/or Morbidity or Mortality of
  Patient Management") on the meters, the Visit level row and the provider's page.
- The Visit level row's Status shows the coders' "Required component present", "Required component absent" or "Not
  required" at the billed level, leads a billed-higher visit with the coders' recommendation, and lists the coders'
  checklist (Yes or Not mentioned).

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

The 12 December canvas changes the tabs and what each holds; every detail stays one click away.

- The tabs are Overview, CDI (with the CDI score), Audit readiness and To fix (`?tab=fix`); Questions and its
  links open To fix, and `hcc` links open CDI.
- The Overview leads with the suggested code and "Coded by provider" (the billed code and the difference), then
  "Why 99309", one row per decision-making table with the coders' verdict against the billed level, then the
  ladder (Suggested, Coded by provider), the meters named by table, Changes, Evidence in the note (with the
  element table), Comment and an Audit readiness summary. The Visit level row is gone into Why and Evidence:
  each table's row in Why carries 0110's coders' verdict and, open, that table's checklist lines; "What 99310
  needs" leads with the coders' recommendation; the element table in Evidence keeps the verdict in its Status.
- Every other Details row moves to CDI, folded; the suspected conditions are decided there, `e` opens CDI at
  Billed codes and Shift+Y works from any tab. "Needs a decision" stays on the Overview.
- The current finding takes the selected-row fill and a ring all round instead of a bar at its left edge, and
  every Disclosure turns a down chevron.
