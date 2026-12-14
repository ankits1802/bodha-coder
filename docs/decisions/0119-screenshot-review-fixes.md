# 0119 Screenshot review fixes: plan standing from the server, edges that scroll, one panel inset and plain words in the logs

Date: 2026-12-14

Context: a review of the sweep's screenshots after [0118](0118-review-and-provider-fixes.md) found 22 faults. HQ
showed a practice whose renewal date had passed as "Ending soon". A phone's tab row clipped "To fix", and some tables
cut their columns without showing that they scrolled. Note review said the same thing two or three ways: "Why" repeated
its table rows and Changes repeated Why, a settled note showed "Approved" in its header and again in a banner, and the
risk read High, Critical and amber at once. Headings were duplicated, cards sat 20 px from their panel's edge beside
headers at 16, and two purple buttons shared one view. The access log and HQ activity wrote "2 rows from 0", "1
seats" and raw role and plan keys. The browser's "Choose File" control was still in use, HQ Spend put six tiles in a
five-column grid, and the sweep never reached several screens.

## Choice

### A plan's standing comes from the server

- **HQ reads Ended by the rule that gates sign-in.** The server sends `plan_ended` with every HQ practice row and
  organization practice row (`deps.plan_ended_on`: the renewal date is before today in the practice's zone, the rule
  that already makes a session billing-only). `practiceStanding` reads an active or trial practice with
  `plan_ended` as Ended. HQ's status, renewal line, filters, overview count and Needs attention, and both
  organization practice tables, use it. The renewal day itself is still Ending soon. Rejected: working it out in
  the browser, whose day and zone are not the practice's.
- **One line for the standing and its day.** The plan tile's note reads "Ended 12 Dec 2026", "Trial · ends 27 Dec
  2026 · 14 days left" or "Active · renews 13 Mar 2027" (`standingLine`), so the separate date tile goes. A
  billing-only session's "Your practice's plan has ended" takes the bad tone, as its Ended dot does.

### Rows that scroll show it

- **`useScrollEdges`** replaces `useOverflowing`: it measures which edges of a sideways scroller hide content.
- **Tab rows and tables fade differently.** A tab row (and the visit-level table) fades its hidden edge with a mask.
  A table puts an overlay beside its scroller instead, because a mask would also fade the fixed-position menus and
  lists its rows open.
- **Pinned columns are never faded.** A pinned column (`Table` `pinned`, cells marked `data-pinned`) takes a soft
  shadow while the other columns scroll under it.
- **Note review's tabs on a phone.** Audit readiness reads Audit (`TabItem.short`), so all four tabs fit beside
  History. "To fix" can still sit partly under the fade on a 390 px phone; it can be reached, and the row visibly
  scrolls.
- **Tables that were cut.** The providers table folds the specialty under the name and keeps its short cells on one
  line. A long header over a number column may wrap (`Th` `wrap`), which fits the organization's insights and the
  phone's billing table.

### Note review says each thing once

- **Why and Changes.** Why opens with the reasoning's summary when every decision-making table carries its own
  part, and keeps the whole sentence otherwise (`whySummary`). The visit row in Changes no longer repeats the
  reasoning, the decision-making grid or the rules shown right above it.
- **Verdicts, quotes and comments.** Each table's verdict names the billed code it is read against ("Required
  component absent against 99214"). A quote listed twice is shown once. A finding's comment row reads "Comment on
  this finding", apart from the note's own Comment.
- **A settled note's status, once.** An approved, exported or audited note says its status in the header only
  ("Audited at 99309 by Casey Coder"), and Reopen moves among the note tools. For a note with code changes, the
  header's status dot takes the visit action's tone, so Billed too high is red there as in the queue.
- **Critical audit risk.** A note held for a critical audit risk is headed "Critical audit risk", as its score and
  risk list are, and the Audit readiness tab's dot is bad while that risk holds the note. Migration 0049 renames
  the headlines already stored ([OPERATIONS](../OPERATIONS.md#migration-0049-critical-audit-risk-headlines)), and
  the demo summary matches.

### Plain words in the logs

- **Counts and days have one home each.** `core.plurals` (`plural`, `counted`, `listed_range`) and
  `core.calendar.calendar_day` replace the copies in the services. New entries count with the right plural ("1
  row", "2 notes") and name a page of a list by its rows ("rows 1 to 2").
- **Names in their words.** An entry names the queue's lane by its name, a role by its title ("as CDI
  specialist"), a plan by its name ("Per chart, 3 seats", from `plans.plan_with_seats` and `renewal_words`), a
  visit-level period as "Q4 2026" or "November 2026" and a day as "30 Jun 2099".
- **History is left alone.** Entries already written keep their words, because the access log and activity are
  never rewritten.
- **Headings and filters.** The access log's Export moves into its page header and the organization's Single
  sign-on tab drops its panel title, so each page has one heading. A date filter with no day shows its name.

### One build per control, one primary per view

- **`FileButton`.** A secondary pill over a hidden file input replaces `FILE_INPUT_CLASSES` and the browser's
  control for single sign-on metadata, CSV import, coder levels, claim responses and remittances.
- **`BackLink`.** Training's review and blind audit screens go back through this quiet link named Training,
  replacing the bold "Assigned to you".
- **Clearinghouse.** SFTP is offered only while the server can keep its secret, or for a connection already on
  SFTP; otherwise Portal upload is the only choice, with no warning. Save is secondary, as in every setup section.
- **One purple button.** The landing and pricing nav's Start free is secondary.
- **Smaller fixes.** Coders get a Help topic for reviewing a project's notes. A legal page writes its effective day
  as it writes its updated day. New project labels its Provider contact row.

### One side inset for every panel (amends 0118)

- **One token.** `--spacing-inset` (16 px, drawn as `px-inset`) is the horizontal inset of everything that lines up
  with a panel's edge: `Panel inset="card"`, `PanelHeader`, `StatCell`, a table's outer cells and `GroupRow`,
  `LinkRow` and `FoldButton`. The rows built beside them follow it, and so do the panels that copied the card's old
  20 px by hand: the provider's request cards, compliance's featured case and bulk audit's flag cards. Vertical
  insets are unchanged. This replaces 0118's scale of 18 px for a list row, 16 px for headers and table edges, and
  20 px for a card and a stat cell.
- **Why 16 and not 20.** About forty Setup, Security and Billing rows already sit at 16 px under their panel
  headers, and so does every table's edge. At 20 px all of those would have moved or been stranded. 16 px is also
  the phone's side gutter.
- **Left as they are.** Some feature rows still bring their own 18 px: Security's rows, Today's checklist and Being
  read, HQ's plan tabs and the visit-level mix. Rows that set `px-4` sit at the same 16 px without naming the token.
  Note review's Visit note panel, the sample bar and the PDF toolbar keep their own insets, as bars and strips do.
  So does the provider's Your note, whose header stays on the 20 px of the PDF toolbar under it. Moving those onto
  the token is a follow-up.
- **The specs check class names.** `panelInset.test` and the `StatGrid` spec assert the `px-inset` and column
  classes, which 0118 had replaced with behaviour checks. They are back because jsdom lays nothing out, so a class
  is the only thing a unit test can see of an inset or a column count. The sweep's screenshots show the result.

### A grid of six

- **`StatGrid` takes `columns`.** `6` lays the cells out two to a row on a phone, three from `sm` and six from
  `2xl`, so HQ Spend and a practice's Spend tab never leave Output tokens alone on a second row. Every other grid
  still fits its cells to its width.
- **Why six only from `2xl`.** At the sweep's 1,280 px, beside the sidebar, six cells would each be about 158 px,
  126 px inside the insets: less than a seven-digit token count ("3,350,000") needs at the 28 px stat size. At
  1,536 px each cell is about 200 px. Rejected: a wider minimum for the auto-fit grid, which still leaves an odd
  cell at some widths.

### The sweep reaches more screens

- **Seeded data.** The sweep world adds a bulk audit project with read notes, and seven nursing facility visits:
  one patient seen six times in November 2026, and one visit billed 99310. It also asks the provider with written
  items to fix.
- **Demo tokens.** The demo model counts a token for every four characters, so Spend by work lists the project.
- **Kept shots.** These cover the CDI, To fix and Audit readiness tabs, the project page with a row open, its
  review queue and a project note, both visit-level periods, the provider's respond page after the code and with
  Doesn't apply ticked, and Help with every topic open.
- **Whole panes, and dark mode.** A kept shot grows the window until no scrolling pane hides anything, and a chosen
  set is kept in dark mode
  ([ARCHITECTURE](../ARCHITECTURE.md#browser-journeys-and-the-production-canary)).

## What follows

- The next release runs migration 0049.
- Tests:
  - backend: `test_hq_plan_ended`, `test_plurals`, `test_calendar`, `test_visit_level_periods` and
    `test_0049_critical_audit_risk_headline`;
  - frontend: `practiceStatus`, `Tabs`, `Table`, `FileButton`, `BackLink`, `whySummary`, `NoteTools`,
    `ClearinghouseSection`, `HelpScreen`, `LandingPage`, `legalPages`, `ProjectForm`, `PlanEnded`, `panelInset`,
    `StatGrid` and `HqSpendScreen`.
- DESIGN.md (Tabs, Tables, Stat grid, Fields, Panel inset, Note review, Help, Clearinghouse, Landing, Plans),
  CORE_API.md and ARCHITECTURE.md (the sweep's kept screens, HQ's `plan_ended`) say the same.
