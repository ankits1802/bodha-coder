# Design review, 13 December 2026

A pass over the 192 full-page pictures the CI screen sweep took of every screen for every role (light theme,
synthetic data), measured against [DESIGN.md](DESIGN.md), the redesigned note review and the approved design
canvas of 12 December. Each finding names the screen, its kind, the issue, the fix and whether it is done.

Findings were sorted four ways before any change:

- **Done**: fixed in this pass, in a shared component where the same fault appears on more than one screen.
- **Not done**: a real issue left for a decision, because fixing it would remove information, change behaviour,
  rename something tests and journeys rely on, or touch content outside design (the reason is given).
- **Kept**: the finding contradicts a rule DESIGN.md or the canvas sets, so the screen stays as specified.
- **Artefact**: the picture shows something the app does not (see below).

A second pass the same day ([0118](decisions/0118-review-and-provider-fixes.md)) fixed the not-done rows that change no behaviour, corrected two rows that said
Done or Kept too early (rounded ticks, Spend's chevron), and added the findings the first list missed (Found on a
second look).

## What the pictures show that the app does not

| Seen | Why |
|---|---|
| A dark ring round the one purple button on most screens | The sweep tabs to the primary action to check it is reachable (`expectPrimaryByKeyboard` in `e2e/sweep/visit.ts`) before it takes the picture: it is the focus ring, and it stays |
| Inter, not SF | The CI machine has no Apple font; Inter is the fallback DESIGN.md names |
| The sidebar stopping at 720 px or sitting mid-page, the claim bar and top bar mid-page on phones | Sticky and fixed elements in a full-page capture |
| Red field errors on sign-up, set password and verify | The keyboard walk leaves fields empty and they are checked when they lose focus |
| Blank sections on the landing page in the default-motion pictures | Sections reveal on scroll and the capture does not scroll; the reduced-motion pictures show every final state and were reviewed instead |
| Bulk audit, Remittances, Inbox (admin, biller, CDI, compliance), Insights Usage and Visit levels empty in the "with data" pictures | The sweep's seed holds no such records, so their filled states were reviewed from the code only |
| Note review's findings panel at its end | It scrolls on its own; the rest of the panel was reviewed from the code |

## Systemic findings

| Kind | Issue | Screens | Fix | Status |
|---|---|---|---|---|
| chevron | Folded rows mixed a right chevron that turns down, a right chevron that rotates 90° and a left-placed chevron with the down chevron of `Disclosure` | Compliance (Flagged providers, Copied text and its patterns), HQ Spend, Security (two-step roles), provider dialog (More), provider page (Questions), Bulk audit flags and notes | `FoldChevron` in `components/ui/Chevron`: a down chevron at the right edge that turns over as the row opens, used by `Disclosure` and every in-place expander | Done |
| duplicate-label | A field label repeated the heading right above it ("Comment" over "Comment on the note"; a finding's "Comment" row over "Comment on …") | Note review, every role | `Field` takes `labelHidden`: the label stays the field's accessible name and is not drawn twice | Done |
| number-alignment | A stat label that wraps pushed its figure below the figures beside it | Today (Waiting on provider more than 2 days), HQ Overview, Spend, Plan | `StatGrid` cells share their rows (CSS subgrid), so labels, figures and notes line up across a row | Done |
| wrap | Stat labels with a dot never wrapped and ran into the next cell | Today on a phone, Today checks | The labelled dot wraps inside its cell | Done |
| helper-sentence | Help showed every topic as an open card of prose | Help, every role | One panel of accordion rows, each topic folded | Done |
| other | A second typeface: monospace for the Entity ID, Reply URL, certificate fingerprints, host key and DNS record | Settings → Security, organization Single sign-on, Clearinghouse, Domains | System font with tabular figures | Done |
| empty-state | Empty states came in four forms: bare text on the page, centred in a tall card, a small left-aligned line, an untitled card | Bulk audit, Remittances, Compliance, Insights Overview and Usage, Visit levels, HQ Usage and Spend, Intake, Domains | One `EmptyState`; `RemoteView` takes `panel` for a page's list; a small size for a list among other things in a panel | Done |
| wrap | Names, dates, times and "1 / 10" broke over two lines while other columns had room | Review queue, Ready to bill, Setup providers, HQ Practices, Activity, Access log, Spend, Team, Today's Up next | Short values do not wrap in those tables; inner table cells take 12 px padding, the outer ones keep 16 px. Code chips still wrap inside their column | Done |
| number-alignment | Counts such as "0 of 1" left-aligned | Training, Quality blind audits | Kept: the Coded columns are already right-aligned in tabular figures (`AssignedTable`, `SampleTable`) | Kept |
| other | Native "Choose File / No file chosen" control | Settings → Security and organization Single sign-on (metadata file) | `FILE_INPUT_CLASSES`, the file button the CSV import already used | Done |
| button-height | Text fields 38 px tall beside 36 px buttons | Recovery codes, Metadata URL with Fetch, Domain with Claim | A field's ring is drawn inside its box (`--shadow-control`), so both are 36 px | Done |
| card-style | The search field was a grey fill while the filters beside it are white with a border | Review queue, Access log, HQ Activity | Search takes the filter style | Done |
| spacing | The header action sat on the title line on some pages and on the subtitle line on others | Today, Review queue, Ready to bill, Bulk audit, Inbox | Header actions centre on the title line | Done |
| heading-scale | Section headings outside a panel were drawn four ways (title3 semibold with or without tracking, title3 bold, headline) | Today, Bulk audit project, Plan, HQ Overview | `SectionHeader` in `components/ui` | Done |
| wording | Plurals: "1 notes", "1 practices" | Compliance, HQ Organizations | Counted words | Done |
| table | Row actions mixed an underlined text button with plain buttons and `···` menus | Organization admins (Remove) | Plain small buttons for row actions (also a charge's Edit and Remove) | Done |
| chevron | A link row's › fell onto a line of its own when the row's facts wrapped | Today's Up next (phone and 1,280 px), My notes, Compliance flagged and copied notes, provider days | `LinkRow`: the facts wrap inside, the › stays at the right edge | Done |
| form | Segmented controls stretched their grey track across a form or page column with the segments at the left | Clearinghouse, Team's role filter | Segmented controls are as wide as their segments | Done |
| card-style | Card insets of 16, 18, 20 and 24 px | Every screen | One scale in `Panel`: rows keep 18 px, headers and table edges 16 px, a card's body `inset="card"` (20 by 18 px), a centred statement `inset="statement"` (28 by 36 px); the 16, 22 and 24 px cards moved onto it (Insights charts, plan billed by organization, blind coding, pattern banner, new practice, the provider's panels, verify). Bars and strips keep their heights; the bulk audit form is the bulk audit builder's | Done |
| purple | Purple outside the primary button | none found | | Kept |
| other | ✓ glyphs or rounded ticks | Setup's step marks, the provider's Addendum signed, the landing pictures (evidence, packet seal, trust, desks, phone toast, the approve toy, the story's seal, safeguards, the workflow's approve icon) | Corrected: the first pass found no ✓ glyph but missed round-capped, round-joined ticks. Each is a straight polyline with mitred joins, square caps, or butt caps where the tick draws in | Done |

## Note review

Pictures: admin on the approved, asked, coder, compliance, provider and ready notes; biller on the approved note;
CDI on the provider note; coder on the coder and ready notes; compliance on the compliance note; reduced motion; phone.

| Kind | Issue | Fix | Status |
|---|---|---|---|
| duplicate-label | "Comment" heading over the field label "Comment on the note" | Label hidden, still the field's name | Done |
| chevron | "What 99214 needs" on a phone without a chevron beside rows that have one | Kept: the row is a `Disclosure` and carries its chevron; the picture was cut at the row | Kept |
| heading-scale | "Comment" smaller than "Audit readiness" and "Why 99214" | Kept: the canvas draws Comment as a 14 px semibold label over its field, not a section title | Kept |
| helper-sentence | "Why 99214" reasoning is an open paragraph | Kept: DESIGN.md's Overview puts the reasoning sentence open with the tables folded below it | Kept |
| heading-scale | Uppercase "Suggested code" beside sentence-case headings; "Coded by provider" in a borderless grey tile | Kept: both are drawn as the canvas and DESIGN.md specify | Kept |
| other | "-$40.42" uses a hyphen | Kept: DESIGN.md writes the estimate this way; changing the money format touches every screen and its tests | Kept |
| button-height | Previous and next note (32 px rounded rectangles) beside 36 px pills in the top bar | Not done: the pair is a joined control; making it pills changes the top bar's shape | Not done |
| duplicate-label | Top-bar title repeats the patient line's provider and place | Not done: the top bar names the note in the queue's order and stays when the header scrolls away | Not done |
| duplicate-label | "Approved" in the status line and again in the approved strip | Not done: the strip holds Reopen and who approved; removing either drops information | Not done |
| other | "Unassigned" for coders against "Assigned to Nobody" for admins | Not done: one is a fact, the other a control only admins have | Not done |
| other | Header "Billed too high" with a dark dot, the level group "Billed higher" with a red one | Not done: the first is the coder lane (dark in every lane list), the second the visit-level group; renaming either changes words the queue, Today and tests use | Not done |
| contrast | Key hint "Q" on the grey Ask for addendum pill | Kept: hints on grey fills use the soft label colour (DESIGN.md) | Kept |
| other | Compliance's audit-readiness tab dot orange beside a red Critical risk dot | Not done: the tab dot marks an item that blocks approval (warn), not the risk's severity | Not done |
| phone | Tab row wraps "To fix 3" onto a second line | `Tabs` scrolls its row sideways in its own track and brings the chosen tab into view; History stays beside it | Done |
| phone | The suggested code sits below the PDF on a phone | Not done: DESIGN.md stacks the note first below 1,024 px | Not done |
| phone | Action bar wraps Approve under Ask for addendum | Two rows on a phone: Claim and More, then the two main actions side by side at half the width each, a long label wrapping inside its button | Done |
| other | Blind audit and training sets use a plain text note viewer instead of the Text / PDF control | Not done: a training set may hold no PDF; reusing the viewer is a feature change | Not done |
| button-height | Send code on the provider link fills the width | Kept: the provider page is built for a phone first and its one action spans the column | Kept |
| duplicate-label | The claim bar's "Claim" label and "Claim $135.61" in its estimate line | Not done: the first labels the codes, the second the amount; the claim bar's words are in journeys | Not done |
| duplicate-label | "Established patient" in the patient line and as the visit type menu's value | Not done: the line states the note for every role, the menu changes it for admins | Not done |
| duplicate-label | Training and blind audit: "Document" under the "Visit note" heading | Not done: left for the training pass | Not done |

## Today

Pictures: admin with data and empty, biller, CDI, coder, compliance, viewer, reduced motion, phone.

| Kind | Issue | Fix | Status |
|---|---|---|---|
| number-alignment | "Waiting on provider more than 2 days" wraps and drops its 0 below the others | Subgrid stat rows | Done |
| wrap | "Billed lower samples to check" runs into the next cell on a phone | Dot labels wrap | Done |
| wrap | Up next row: "Elena Varga · Office · seen 25 Nov" wraps, and the due time and › fall to a line of their own | Up next and Being read take the full width each below 1,440 px, and `LinkRow` keeps the › at the right edge | Done |
| spacing | Get set up: the feature switches start left of the step names, so they read as steps | Switches indented to the step text | Done |
| heading-scale | "Up next", "Being read", "Assigned to you" at 20 px outside their cards, "Get set up" at 17 px inside | `SectionHeader` for the three outside; Get set up keeps its panel header | Done |
| duplicate-label | "1 due within a day" under every lane; "0 due within a day" eight times when empty | Not done: the note is the lane's second figure; hiding zero drops it | Not done |
| other | "Hide" only once providers are in | Kept: DESIGN.md (First steps) | Kept |
| duplicate-label | Viewer: Upload notes (primary) and "Upload more" beside Being read | Not done: one is the page action, the other the panel's link; both are specified | Not done |
| chevron | "Overdue ›" | Kept: the whole row is a link to the note, so › is the navigation chevron; the wrap that left it alone is fixed above | Kept |

## Review queue

Pictures: admin with data and empty, biller, CDI, coder, compliance, phone.

| Kind | Issue | Fix | Status |
|---|---|---|---|
| wrap | "Owen / Halvorsen", "Elena / Varga" and code chips wrap while Assigned is empty | Names do not wrap; tighter inner padding; code chips still wrap inside their column | Done |
| card-style | Search field grey, filters white with a border | Search takes the filter style | Done |
| helper-sentence | "5 notes, sorted by when they're due" | The subtitle states the count; the Sort menu (Due date) already shows the order | Done |
| other | Review next is secondary while Today's Start reviewing is primary | Kept: the queue's one action leads to the same place as a row; Today carries the primary (DESIGN.md) | Kept |
| empty-state | Assigned blank, Suggested "—" | Not done: an unassigned note shows no avatar by design; a dash in every row adds noise | Not done |
| table | Only selectable rows show a checkbox (compliance) | Kept: rows a role may not select carry none | Kept |
| other | Saved views look like a segmented control with nothing chosen | Kept: nothing is chosen while the filters match no saved view | Kept |
| phone | The table scrolls sideways inside its panel | Kept: tables scroll inside their panel (DESIGN.md) | Kept |
| number-alignment | The impact "-$40.42" and "$0.00" sit left under the suggested code | Not done: the impact is the suggested code's second line in one cell; a column of its own changes the table | Not done |
| table | Status words at 13 px sit low beside 14 to 15 px cells (also Ready to bill, Team, Quality) | `StatusDot` `size="cell"` in table cells (queue, Ready to bill, Team, Quality, HQ, providers, payors, remittances); lists keep the subhead size and footnote lines stay small | Done |

## Upload notes, Bulk audit, New project

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Bulk audit (empty) | empty-state | "No projects yet" as bare text | In the panel's empty state | Done |
| Upload notes | helper-sentence | "PDF or Word (.docx), as many as you like" | Kept: DESIGN.md (Drop area) | Kept |
| Upload notes | card-style | Dashed drop area inside a card | Kept: DESIGN.md (Drop area) | Kept |
| Upload notes (no providers) | helper-sentence | "Add a provider in Practice setup first." | Not done: it states why the page cannot be used and carries its button | Not done |
| New project | other | No primary until notes are chosen | Kept: the upload bar's primary appears with the files (DESIGN.md) | Kept |

## Compliance

| Kind | Issue | Fix | Status |
|---|---|---|---|
| wording | "1 notes" | Counted word | Done |
| chevron | Flagged providers and Copied text rows turned a right chevron down | `FoldChevron` | Done |
| empty-state | "Nothing waiting for compliance" bare while Flagged providers and Copied text are cards | In a panel | Done |
| button-height | Open note, Keep as billed (plain), Ask for addendum (secondary) and Confirm and approve (primary) in one row | Kept: three ranks of one action group | Kept |
| helper-sentence | The critical risk's sentence is open | Not done: it is the case's finding, not an explanation of the screen | Not done |
| other | Month menu and a 14 days / 30 days / Quarter control on one screen | Not done: they filter different panels | Not done |
| chevron | "Provider days ›" | Kept: the row opens the list it counts | Kept |

## Ready to bill and Remittances

| Kind | Issue | Fix | Status |
|---|---|---|---|
| wrap | Patient and provider names, "Avery Admin · 20:15" and code chips wrap | Names and times do not wrap | Done |
| duplicate-label | "Ready to bill" as tab, title and first stat | Not done: the stat is a figure that opens its list | Not done |
| empty-state | Remittances: "No remittance files yet" bare beside the Appeal windows card | In a panel | Done |
| button-height | The CSV menu (compact, 30 px) beside Export (36 px) | Kept: menus in a header use the compact pill (DESIGN.md) | Kept |

## Inbox

| Kind | Issue | Fix | Status |
|---|---|---|---|
| empty-state | "Nothing here" | Not done: wording shared with the tests | Not done |
| other | Mark all read shown, disabled, when empty | Not done: behaviour | Not done |

## Insights

Pictures: Overview (admin, compliance, viewer; empty), Quality, Visit levels, Usage, Access log.

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Overview (empty) | empty-state | "No notes read in this period" bare above a carded empty state | In a panel | Done |
| Usage | empty-state | "No usage recorded in this period" bare | In a panel | Done |
| Visit levels | empty-state | Small left-aligned empty lines | The shared `EmptyState`, centred like Overview's | Done |
| Visit levels | other | "Practice —" with nothing read | The share line is left out when there is no share | Done |
| Quality | number-alignment | "Coded 0 of 1" left-aligned | Kept: the column is already right-aligned in tabular figures | Kept |
| Access log | wrap | Time, person and note link wrap | Do not wrap | Done |
| Access log | card-style | Grey search fields beside white filters | Search takes the filter style | Done |
| Access log | other | Machine strings in Detail ("2026-12-12 to 2026-12-12", "1 rows") | Not done: the server writes the detail | Not done |
| Access log | other | 130 rows on one page | Not done: paging is behaviour | Not done |
| Overview | duplicate-label | The difference stat and the card below it | Not done: the card breaks the stat down | Not done |
| Every tab | other | Three period controls | Not done: each tab's period is a different kind of range | Not done |

## Settings: Setup

Pictures: every section, with data and empty.

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Shared | spacing | The progress bar floats alone at the right under "1 of 12 complete" | Under the count | Done |
| Providers | wrap | "Elena / Varga MD" wraps | Names do not wrap; tighter inner padding | Done |
| Providers | table | Edit and Remove scroll out of view at 1,280 px | The actions column is pinned at the right edge on the surface colour while the table scrolls, as Insights pins provider names at the left | Done |
| Features | form | Three Save buttons ("Save features", "Save", "Save") | Not done: three panels each save their own settings; their names are in tests | Not done |
| Clearinghouse | duplicate-label | Heading "Clearinghouse" over a field "Clearinghouse" | Not done: the field is the clearinghouse's name and its label is the accessible name tests use | Not done |
| Clearinghouse, Intake, EHR | form | Free-text fields for yes/no, durations and lists; State as text | Not done: field types are behaviour | Not done |
| EHR connection | heading-scale | Sub-headings in the field-label style | Not done: left for the setup pass | Not done |
| Section list | other | The status circle hides on the selected row; five sections have none | Not done: sections without a step carry no marker by design | Not done |
| Insurance payors, Payments | other | Add payor and Add charge secondary while Add provider is primary | Kept: one primary per screen; providers are the first step | Kept |

## Settings: Team, Plan, Security; Account; New practice

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Security | chevron | Two-step roles row with a right chevron that rotates 90° | `FoldChevron` | Done |
| Security, organization Single sign-on | other | Monospace values | System font | Done |
| Security, organization Single sign-on | other | Native file input | Styled file button | Done |
| Security, Account, Team | button-height | 38 px fields beside 36 px buttons | One height | Done |
| Team | other | Role filter stretched across the page | Segmented controls are as wide as their segments | Done |
| Plan | card-style | Two plan cards in a three-column grid | Not done: the grid holds a third card for Coding practices | Not done |
| Plan | helper-sentence | "rate arranged with Bodha" | Kept: DESIGN.md (Plan cards) | Kept |
| Account | empty-state | "No signature yet" in a 5:2 frame | Kept: the frame is the signature's shape (DESIGN.md) | Kept |
| Account | other | Devices named "Unknown" | Not done: the server reads the device | Not done |
| Account | card-style | Some panels draw a divider under their title (Appearance, Practices, Signed-in devices), others not (Signature, Email) | Not done: left for the account pass | Not done |
| Quality | other | Date fields write "14 Sept 2026" while lists write "12 Dec" | Every short month is written in three letters by the shared formatters ("14 Sep 2026", "12 Dec"); typed dates are read as before, "Sept" included | Done |

## HQ and organizations

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Practices | wrap | "1 / 10", emails, "Renews 12 Mar 2027" and practice names wrap | Do not wrap | Done |
| Organizations | wording | "1 practices · 0 billed together" | Counted word | Done |
| Spend | chevron | Practice rows open with a left chevron | `FoldChevron`; the second pass moved it from after the name to its own last column (below) | Done |
| Spend | wrap | "$0.50 per chart" wraps | Does not wrap | Done |
| Spend | card-style | Six stats in a five-column grid leave one alone | Not done: needs a grid that balances its rows by count | Not done |
| Activity | wrap | "By" and "Practice" names wrap | Do not wrap | Done |
| Activity | card-style | Grey search beside white menus | Search takes the filter style | Done |
| Demo requests | card-style | The only table drawn on the page background | In a panel | Done |
| Usage, Spend | empty-state | Tall card against a small grey line | The shared `EmptyState`: Costly notes now matches No stalls | Done |
| Overview | heading-scale | "Needs attention" and "Most waiting" outside their cards, others inside | `SectionHeader` | Done |
| Organization admins | table | Remove as an underlined text button | Plain small button | Done |
| Practice, plan ended | other | "Ending soon" with a past date | Not done: the standing comes from the server | Not done |
| Organization tabs | other | The tab row sits above the title and hugs its tabs; HQ's spans the width under the title | Not done: two shells; left for the organization pass | Not done |
| Several | wording | "Billed together" and "Combined billing", "Activity" and "Activity log" | Not done: words in tests and journeys | Not done |

## Public pages, sign-in and phones

| Screen | Kind | Issue | Fix | Status |
|---|---|---|---|---|
| Landing, Pricing | purple | Nav "Start free" and the hero's "Start free trial" both purple | Kept: one primary per region (DESIGN.md, Landing page) | Kept |
| Sign-in and its siblings | card-style | Grouped email and password box against separate fields | Kept: the grouped box is the sign-in design | Kept |
| Expired links | button-height | "Start again" and "Get a new link" as bare text | `ExpiredLink`: one line, "This link has expired.", and the way forward as a secondary button | Done |
| Verify | other | Its own frame and a full-width code field | The public frame at its record width, the brand at the same height as sign-in, the code field beside Verify | Done |
| Legal (Subprocessors) | table | Names break one word per line in the text column | Not done: the tables follow the document's reading width | Not done |
| Legal (BAA, Acceptable Use) | other | A contact address named twice, the old domain | Not done: legal content is the owner's | Not done |
| Queue, Billing (phone) | phone | Tables scroll sideways | Kept: tables scroll inside their panel (DESIGN.md) | Kept |
| Today (phone) | wrap | Stat labels overlap | Dot labels wrap | Done |
| Sign-in, sign-up, set password, verify, expired links | card-style | Not one frame: a grouped field box against separate fields, a title on some, the brand at different heights, bare-text actions, three wordings for an expired link | `AuthFrame` places the brand at one height near the top, every page has one `AuthTitle` (sign-in shows "Sign in"), and every expired link reads the same with a button. The grouped email and password box stays (Kept above) | Done |
| Landing (reduced motion) | left-bar | The Queue picture's current row marked by a bar at its left edge | A ring all round the row | Done |
| Landing (reduced motion) | chevron | Questions folded behind a round + | The down chevron | Done |
| Landing | chevron | "See all plans ›" | Kept: it navigates to Pricing | Kept |

## Found on a second look

| Kind | Issue | Screens | Fix | Status |
|---|---|---|---|---|
| chevron | The chevron fell mid-row on a phone when the dots beside the name wrapped | Compliance (Flagged providers, Copied text and its patterns) | `FoldButton`: the facts wrap inside, the chevron stays at the right edge, centred | Done |
| chevron | The chevron sat after the practice name in the first column | HQ Spend, a practice's Spend tab | A chevron button named "Providers of Lakeside" in the row's last column (`FoldIconButton`) | Done |
| chevron | The claim bar's chevron turned on its own timing | Note review on a phone | The shared `FoldChevron` | Done |
| chevron | Folds without the down chevron: the provider's own note, and earlier intake addresses in a native `<details>` | Provider link, Setup and organization email intake | The shared `Disclosure` | Done |
| other | Link rows built by hand instead of `LinkRow` | HQ Overview (Needs attention), Inbox | `LinkRow` | Done |
| other | `LinkRow`'s focus ring clipped by its panel | Today, My notes, Compliance, HQ, Inbox | The ring is drawn inside the row | Done |
| empty-state | Bare text for an empty list: no coders to assign (its summary read "All coders"), no suggestions in training feedback | Setup Features, Training | `EmptyState`; the summary reads "No active coders" | Done |
| empty-state | A blank Last read for a note not read yet | HQ Spend (Costly notes) | "—" | Done |
| wrap | Member names and emails, and costly notes' practice and provider names, wrapped | Team, HQ Spend | Do not wrap | Done |

## Counts

Every row above, by kind. The row that records a clean check (no purple outside the primary button) counts as
Kept; the capture artefacts are not counted. Done means the code changed; the next CI sweep's
pictures are the check that each fix looks as intended.

| Kind | Found | Done | Not done | Kept |
|---|---|---|---|---|
| other | 31 | 11 | 14 | 6 |
| chevron | 14 | 10 | 0 | 4 |
| wrap | 13 | 13 | 0 | 0 |
| empty-state | 13 | 10 | 2 | 1 |
| duplicate-label | 12 | 2 | 10 | 0 |
| card-style | 12 | 7 | 3 | 2 |
| helper-sentence | 7 | 2 | 2 | 3 |
| button-height | 7 | 3 | 1 | 3 |
| heading-scale | 6 | 3 | 1 | 2 |
| table | 6 | 4 | 1 | 1 |
| number-alignment | 5 | 2 | 1 | 2 |
| phone | 5 | 2 | 1 | 2 |
| wording | 4 | 3 | 1 | 0 |
| spacing | 3 | 3 | 0 | 0 |
| form | 3 | 1 | 2 | 0 |
| purple | 2 | 0 | 0 | 2 |
| contrast | 1 | 0 | 0 | 1 |
| left-bar | 1 | 1 | 0 | 0 |
| all | 145 | 77 | 39 | 29 |

Of the 77 done, 58 were done in the first pass. Its 17 systemic rows were each fixed once in a shared piece (`components/ui`: `Chevron`'s
`FoldChevron`, `Field`, `StatGrid`, `EmptyState`, `RemoteView`, `Table`, `PageHeader`, `SectionHeader`, `LinkRow`,
`SegmentedControl`, `SearchField`, the field styles; `components/shared`: `NoteLinkRow`, the day checks list,
single sign-on and intake). The 41 per-screen rows are mostly those fixes as seen on one screen, plus fixes
made on the screen itself: the plurals, the queue's subtitle, the setup progress bar, Today's layout and setup
indent, the HQ demo requests panel, the Visit levels share line, the charge and organization admin row actions,
and the landing page's questions and desk picture. The second pass's 19 were also made in shared pieces
(`FoldButton` and `FoldIconButton`, `Panel`'s inset scale, `StatusDot`'s cell size, `Tabs`' sideways scroll,
`AuthFrame` with `AuthTitle` and `ExpiredLink`, the shared day formatter, `LinkRow`'s inset focus ring), then
used on each screen named above.
