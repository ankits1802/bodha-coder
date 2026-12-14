# 0112 Note review after 12 December: why the level holds, CDI as the home of the details, To fix, and Approve first

Date: 2026-12-13

Context: the owner approved the 12 December canvas for note review (Overview, CDI and "To fix" boards) and the
provider's note page ("Provider: what to fix"), then added rules while it was built: nothing that explains a
decision is removed, every folded row turns a down chevron at its right edge, density never goes down (a short
summary on each row, every detail one click away), the decision-making tables are named exactly as the
practice's coders name them, and each table reports its verdict against the billed level the way the coders
write it. The screens of [0104](0104-note-review-in-four-tabs.md) led with the answer but kept a long Details
list on the Overview, asked the coder to tick Ask or Skip on each of Bodha's questions, made Ask for addendum
the primary button whenever a question was open, and marked the keyboard-current row with a bar at its left
edge, which the owner no longer wants anywhere.

## Choice

- **Overview.** The suggested code in display numerals; at the right "Coded by provider", the billed code and
  the estimated difference (the struck "Billed" line is gone). Then "Why 99309": the visit finding's
  reasoning, Bodha's own reading when a check lowered it (rail), a higher code it does not suggest (blocked) and
  an alternative code, then one accordion row per table of the practice's grid, "Number and Complexity of
  Problems Addressed", "Amount and/or Complexity of Data to be Reviewed and Analyzed", "Risk of Complications
  and/or Morbidity or Mortality of Patient Management" (and Time when the reading has a time item). On the row:
  the verdict against the billed level ("Required component present", "Required component absent", "Not
  required"), the element's rule and the level reached. Open: every counted item with its quotes and every item
  not counted with its reason, the quotes Bodha could not find, and the coders' checklist with each line Yes or
  Not mentioned. Then "What 99310 needs" (per table "Any one element should qualify" and its lines, else the
  gaps as before, and the next level's needs) and "Rules and alternatives" (the Why panel). The first table
  opens by default. Then the ladder (roles Suggested and Coded by provider), the meters labelled with the table
  names, Changes, Evidence in the note (folded: the quotes and the table of needs against what the note shows),
  the note's Comment thread and an Audit readiness summary with Open.
- **The coders' tables come from the reading when it has them** (the field names below were a guess; see
  Amended on merge for the ones the engine stores). The engine is being taught to store each
  table's verdict, checklist and recommendation on the visit finding. The screen reads `detail.tables`, a list
  of `{element: "problems" | "data" | "risk", verdict: "present" | "absent" | "not_required", level,
  checklist: [{label, present}], needs: {qualify, lines}}`, and renders whatever of it exists. Without it
  (every reading stored before) the verdict follows from `detail.levels`: met is present; short is not required
  when two other tables meet the billed level, else absent. The checklist is then not drawn rather than
  rebuilt from the counted items in a second place; the counted items stay. A not-counted reason the screen does
  not know reads in words from its key ("not listed as a problem").
- **CDI.** Medical necessity, MEAT and Specificity gaps as headings in the label colour, the CDI score in display
  numerals at the right (and in the tab instead of a count). Each condition and each gap is an accordion row
  with its summary on the row (the MEAT marks, read aloud inside the row's name, and the word; the gap's
  rationale on one line and its priority dot) and its detail inside. Then, folded, every row the Overview's
  Details held except Changes and the Visit level row: Notes for provider education (each MEAT sentence),
  Suggested assessment and plan, Code linking, Guidance, Same day, Claim checks, Risk adjustment, Quality
  measures, Supported codes and Billed codes. The suspected conditions are decided there (`j`, `k`, `y`, `n`);
  Shift+Y works from any tab and `e` opens CDI at Billed codes. "Needs a decision" stays on the Overview and
  names "CDI · Risk adjustment" for a blocking suspected condition; Changes, which holds the decisions that set
  the claim, stays on the Overview.
- **To fix replaces Questions** (`?tab=fix`; `tab=questions` and `filter=questions` open it). One list of
  everything the provider could fix, grouped: Questions (Bodha's), Findings in the note (the audit's own
  findings), Specificity (specificity gaps), Medical necessity (a No medical necessity risk, and each condition
  whose MEAT is not met) and Missing from the note (required elements not present: the "data gaps" of the brief).
  Audit risks are labels, not things to write, and never become items. Everything is included until "Leave out"
  is pressed; nothing must be decided. For Bodha's questions Leave out stores the existing choice (Skip, or Keep
  and its code for a billed diagnosis, with its reason), so routing, `y` and `n` are unchanged; the other items
  keep what is left out in `?leave=`, which a send clears and which is not carried to another note.
- **The server words the items.** `services.fix_items` turns the current findings and the audit into items with
  provider wording: an audit finding's own statement; for a specificity gap a fixed request about the note's own
  words ("Please document any further detail you can confirm about “Generalized pain”"), never the gap's title,
  recommendation or suggested wording, which name the diagnosis Bodha would code and so lead; for MEAT "Please
  document whether Generalized pain was monitored, evaluated, assessed or treated at this visit, and how", which
  presumes nothing; for medical necessity "Please document the reason for this visit and the clinical need for the
  care you provided"; for a missing element "Not found in the note: Provider signature." Any wording
  `written_questions.plain_for_provider` refuses (a code, money, or a word of levels, billing, coding, payers or
  audits: "high-level visit", "upcoding", "billed") is never offered, so no Send is refused for one and nothing of
  the kind reaches the provider; a clinical "A1c level" passes. `NoteDetail.fixes` carries `key`, `group`, `text`,
  `finding_key` and `asked` (an open or answered request already holds its written key). Rejected: wording the
  items in the browser (a second copy of the code and money rules, and a Send the server could refuse).
- **Ask for addendum** sends the included items as written questions on the existing `written` field, prefilled
  in the dialog where the asker may edit or remove them; Bodha's questions go as before. A person may now send
  ten questions of their own (`MAX_WRITTEN`, the request body's limit too); more keep Send off with a warning.
- **The provider sees What to fix.** `ProviderRequest.fixes` lists, for an open questions
  request, each question's own words with its kind from `provider_missing.question_kind`, and for a level
  request its Short elements; wording that names a code or money is held back (the kind stays). It never holds
  a code, money, an audit label or a coder's comment; the email still lists kinds only. The page shows it above
  the questions in place of What's missing.
- **Approve first.** In the claim bar Approve and Confirm are the primary button for coders and compliance alike.
  Approve names the visit code the claim will carry: the suggestion once accepted ("Approve 99309"), the billed
  code once kept, no code while the level waits for a decision; Ask for addendum · N is secondary and counts what To fix includes. "Approve without asking"
  is gone. The phone layout and the shortcuts are unchanged.
- **No accent bar at a left edge.** The keyboard-current row takes the selected-row fill and a ring in the focus
  colour all round (note review and the landing's sample note); the landing's evidence quote and the training
  quotes sit in a tinted block. Every Disclosure turns a down chevron. The cards touched keep the panel radius,
  the hairline border or panel shadow, and the panel padding.

## Where everything shown before now lives

| Before | Now |
|---|---|
| Overview: Needs a decision, same visit, Separate visits | Overview, first, unchanged; places read "CDI · Risk adjustment" and "To fix" |
| Overview: Suggested code or Billed code, status line | Overview hero |
| Overview: struck "Billed 99214", estimated difference | Overview hero, Coded by provider |
| Overview: ladder, meters | Overview after Why; roles Suggested / Coded by provider; meters named by table |
| Overview: Evidence in the note | Overview, folded row with its count |
| Details · Visit level: element table with quotes and time | Evidence in the note (folded) |
| Details · Visit level: lead sentence, rail, blocked | Why, under the heading |
| Details · Visit level: To support X needs one of | Why · What X needs |
| Details · Visit level: not counted in full, not found in the note | Why, in each table's row with its reason |
| Details · Changes | Overview, folded, open while a decision waits |
| Details · Suggested assessment and plan, Claim checks, Guidance, Risk adjustment, Quality measures, Same day, Supported codes, Billed codes | CDI, folded rows |
| CDI: Medical necessity, note, CDI score | CDI header, score in display numerals and in the tab |
| CDI: MEAT tick or cross, name, code, word, M E A T marks | CDI MEAT row (the word in its status colour carries the tick's state) |
| CDI: MEAT sentence, element quotes, evidence quotes | CDI MEAT row, open; sentences also in Notes for provider education |
| CDI: Specificity gaps (code change, title, priority, rationale, quote, recommendation, wording) | CDI gap rows: title, rationale line and priority on the row, the rest open |
| CDI: Code linking rows | CDI, Code linking row |
| Audit readiness: everything | Audit readiness, unchanged; its figures also summed up on the Overview |
| Questions: "2 of 3 will be asked" | To fix: "5 of 6 included" |
| Questions: each question, Ask / Skip or Keep, kind, quote check, Decide again | To fix row: words, kind and dots, Leave out (the same stored choice) |
| Questions: reason, quotes, answer choices | To fix row, open |
| Questions: override reason, comment | Under the To fix row |
| Questions: Ask for addendum, Sent to the provider | To fix, below the list |
| Provider: What's missing | What to fix (each item's words and kind); the email keeps the kinds |

## Follows

- Amends [0104](0104-note-review-in-four-tabs.md) (the tabs, the Overview, Details moved to CDI, the current
  row), [0106](0106-whats-missing-for-the-provider.md) (What to fix replaces What's missing on the page),
  [0108](0108-meat-by-element.md) (the marks sit in the condition's row and are read in its name),
  [0070](0070-written-questions-and-the-summary.md) (ten written questions; Ask for addendum is never the
  primary) and [0066](0066-ask-for-addendum-and-questions-first.md) (Approve is the primary even with questions
  open).
- API: `NoteDetail.fixes` and `ProviderRequest.fixes` (new), `AskBody.written` up to ten. No migration. `ProviderRequest.missing` stays beside it for one release, unread by the page, so a provider page still on the previous build keeps working while the backend goes out first; it is removed on 2026-12-20. Release the backend before the frontend.
- `written_questions.leading_reason`, `sendable`, `plain_for_provider` and `written_key` are the pieces
  the fix items and the provider lines share with the written questions, so the three cannot disagree.
- Every item sent becomes a written question the provider answers in their own words, and a line of the addendum.
  Editing an item's words in the dialog keys it as a new question, so the original item is not marked Asked.
- Tests: `backend/tests/services/test_fix_items.py`, `test_written_questions.py`, `test_provider_missing.py`,
  `backend/tests/api/test_fix_items_view.py` (nothing forbidden reaches the provider), `test_provider_notes.py`,
  `test_level_confirmations.py`; `frontend/src/features/note-review/__tests__/VisitWhy.test.tsx`,
  `OverviewHero.test.tsx`, `ReadinessSummary.test.tsx`, `CdiTab.test.tsx`, `cdiView.test.ts`,
  `MeatList.test.tsx`, `ReviewTabs.test.tsx`, `ReviewPanel.test.tsx`, `reviewTabs.test.ts`, `fixChoices.test.ts`,
  `askRequest.test.ts`, `ClaimBar.test.tsx`, `DecisionNeeded.test.tsx`; `features/respond/__tests__/fixes.test.ts`;
  the journeys `coder-review`, `ask-provider`, `compliance-ask` and `provider-account`.
- Closed on merge: the engine's fields landed under other names, and `whyView.ts` reads them (Amended on merge).

## Amended on merge, 2026-12-13

This branch was merged with [0110](0110-visit-level-fixes-of-12-december.md), which stores the coders' tables on
the visit finding's detail under these names, not `detail.tables`:

- `levels`: one row per element, `{element, needed, shown, met, component, quotes}`. `component` is the coders'
  verdict at the billed level, `present`, `absent` or `not_required` (`services.level_card._component`), and
  `null` for Time and when the billed code has no decision-making level. Each Why table row shows it with its
  dot (present ok, absent warn, not required neutral, one map, `visitLevel.COMPONENT_TONES`, shared with the
  element table's Status) and `shown` as the level reached. A row without `component` (readings stored before
  0110) keeps the verdict worked out from `met` as above; Time keeps Met or Short.
- `checklist`: `[{table, item, mark}]` (`services.level_tables.checklist_marks`), `table` "Table A", "Table B" or
  "Table C" (`codes.mdm_tables.TABLES`: problems, data, risk), `mark` `yes` or `not_mentioned`. Each table's
  row, open, lists its own lines under "Checklist · Table A", each Yes or Not mentioned at the right
  (`visitLevel.CODERS_TABLES` maps an element to its table). A reading without it draws no checklist.
- `recommendation`: the coders' template (`services.level_tables.level_recommendation`, "Documentation supports
  only Low MDM – 99308. To meet Moderate MDM, document: Table C (any one element should qualify): ..."),
  for the billed level when billed higher, else the next level up; also the first line of `why.would_change`.
  "What 99309 needs" (billed higher with a recommendation or gaps to show, Not met at the right) or "What the
  next level needs" leads with it; the `gaps` ("To support 99309 the note needs one of:") show only when there
  is none, and `next_level_needs` follow under "Next level needs" either way, so nothing the reading says
  about the next level is dropped. The per-table `needs: {qualify, lines}` and "Any one element should
  qualify" are not drawn: the recommendation carries each table's qualifying rule and rows in its own words.
- `evidence_items` (`{element, kind, label, quotes, level, counted, why}`) and `unverified`
  (`{element, item, field, quote}`) were already read as designed. 0110's not-counted reasons (`not_listed`,
  `managed_elsewhere`, `not_intensive`, `convention_off`, `wounds_not_shown`, `kind_not_shown`, the new
  `no_plan` and `generic_plan` wording) read from `REVIEW_TEXT.level.reasons`; the new problem kinds
  (`acute_uncomplicated_inpatient`, `multiple_morbidities_intensive`) have their words.
- One home for the words: the tables are named by `MDM_ELEMENT_LABELS` (`lib/labels.ts`) and the verdicts by
  `REVIEW_TEXT.level.components`; the Visit level row's lead and checklist of 0110 (`VisitLevelNotes`) are gone
  into Why, which amends 0110.
- Fix items take the audit as `audit_wording.aligned_audit` shows it, the same one the note detail's audit
  section shows.
- Tests: `frontend/src/features/note-review/__tests__/levelTables.test.tsx` (the real fields, and readings
  without them) and `VisitWhy.test.tsx`.

## Amended by 0118, 2026-12-13

[0118](0118-review-and-provider-fixes.md) changes four things above. An audit finding is worded "Please review and
document, if it applies to this visit: <title>." and a missing element "Please document the <element> if it applies
to this visit.", not as statements. What is left out is no longer kept in `?leave=`: Leave out is a decision
stored on the server (`fix:<key>`, `skip` or `ask`) and lasts past a send. An item sent in edited words carries its
key (`fix_key`) and is marked Asked, and the same item is never asked twice. The dialog prefills at most ten items
and says how many wait, so it never opens blocked. A provider may answer a written item Doesn't apply.

## Amended by 0120, 2026-12-14

[0120](0120-note-review-14-dec.md) moves Audit readiness into the Overview, open after Comment (the summary
and its Open are gone, and the tab with them), opens all three decision-making tables, moves every code change
but the visit level's to CDI as Documented, not billed, opens CDI's sections and rows, moves Notes for provider
education and the suggested assessment and plan to To fix, and orders To fix missing from the note, medical
necessity, specificity, findings, notes for the provider, questions.
