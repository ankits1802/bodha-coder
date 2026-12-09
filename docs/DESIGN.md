# Design system

The approved screens are the Bodha Assure design canvas. These rules bind every screen.

## Type

One family: the Apple system font (`-apple-system, BlinkMacSystemFont, "SF Pro Text"` and
`"SF Pro Display"` for titles), with Inter where SF is unavailable. No serif, no italic display
face, no separate code font: codes use the same family with tabular figures.

| Role | Size and weight |
|---|---|
| Large title | 34, bold, tracking -0.025em |
| Title | 20 to 24, semibold |
| Headline | 15 to 17, semibold |
| Body | 14, regular |
| Secondary | 12.5 to 13, regular, secondary label colour |

Text size follows the person's Appearance choice ([0065](decisions/0065-appearance.md)): every text token is
its size times `--text-scale`, 1 for Default, 1.125 for Large and 1.25 for Larger (body 14, 15.75, 17.5).
Large titles and the landing's display sizes grow by half as much (`--display-scale` 1, 1.0625, 1.125), so a
title still fits a phone. Spacing, control heights and layout widths do not scale; rows wrap and tables
scroll inside their panel instead. Pictures of the product on the landing page keep their drawn sizes.

## Colour

Light is the default; Dark is the same tokens with other values, chosen by the person or by the system
(`data-theme` on `<html>`, else `prefers-color-scheme`). Contrast is measured on the surface it sits on.

| Token | Light | Dark | Use |
|---|---|---|---|
| page | #FAFAF8 | #111113 | page background |
| surface | #FFFFFF | #1C1C1E | panels, dialogs, menus |
| sidebar | #F2F2F4 | #18181A | navigation |
| separator | #E5E5EA | #3A3A3C | lines |
| label | #1D1D1F | #F5F5F7 (15.6:1 on surface) | text |
| secondary, tertiary | #6E6E73 | #AEAEB2 (7.7:1 on surface, 5.1:1 on the lightest fill) | secondary text and the smallest labels |
| action | #3A2470 (hover #2D1B59) | #7357CC (hover #664CBA); white text 5.3:1 and 6.4:1, 3.2:1 against the surface | the primary action button only |
| ok, warn, bad, low | #34C759, #FF9F0A, #FF3B30, #0A84FF | #30D158, #FF9F0A, #FF453A, #0A84FF | status dots and fills |
| ok, warn, bad text | #1F7A35 (5.4:1 on white, 4.9:1 on the sidebar grey), #C93400, #D70015 | #30D158 (8.4:1), #FFA930 (8.9:1), #FF6961 (6.0:1, 5.1:1 on row fills) | status words |
| focus | #1D1D1F | #F5F5F7 | focus ring and the current finding's bar |
| inverse, on inverse | #1D1D1F on #FFFFFF | #F5F5F7 on #1C1C1E | the chosen calendar day, count badges, dark fills in product pictures |
| segment on | #FFFFFF | #48484C | the chosen segment and tab |
| chart bar, low, ok, warn, bad | #48484A, #0A6FE0, #30A64A, #E08A00, #E0352B | #AEAEB2, #409CFF, #30D158, #FF9F0A, #FF6961 (6.0:1 or more against the surface) | charts |
| shade | #000000 | #FFFFFF | edges drawn as rings (`color-mix` at a few percent); drop shadows stay black |

Some tokens keep one value in both themes, because they stand for something that does not change with
the screen: white (text on purple and on status fills, toggle knobs), paper and ink (#FFFFFF and #1D1D1F:
the signature pad, adopted signatures and the two-step QR code, so a signature is always captured and
stored dark on white; the pages of the PDF view, whose highlights ring in ink), the landing's dark band (#1D1D1F with #AEAEB2) and the phone in its pictures.
Colours exist only as tokens in `app/globals.css`; components and CSS modules use the tokens.

Status is a small dot beside a word, never colour alone. Purple appears on the primary action button and
nowhere else, in both themes.

## Appearance

Account (practice, first on the page; the account menu's Appearance opens it there) and Security (HQ, last) carry an Appearance panel: Theme (System, Light, Dark), Text size
(Default, Large, Larger) and Reduce motion (System, On, Off), each a segmented control on its own row with
its name, no helper copy. A choice applies at once, without a reload, is kept on the device and saved for
the person, so it follows them to every device. Public pages and sign-in use the system settings and
whatever this device keeps.

## Shape and controls

Grouped panels with 14px radius, pill buttons (primary, secondary, plain, danger), segmented
controls, macOS-style sidebar with small line icons, toggles in system green. One primary action
per screen. No helper sentences: labels, layout and state carry the meaning.

Every screen of the app spans the whole width beside the sidebar, at every window size, and note review
the whole window ([0087](decisions/0087-wider-screens-and-quicker-setup.md)). No page or panel caps its
own width; a paragraph may keep a reading width inside its panel. Dialogs, drawers, sign-in and the
provider page keep their own widths.

## Controls

The app draws its own lists and calendars; no native select or date input appears anywhere. Neither
control uses the action colour.

| Control | Behaviour |
|---|---|
| Select | A field-shaped button with the chosen label and a chevron. It opens a floating list below the field, or above it when there is no room, at most 320 px tall and scrolling, never clipped by a dialog or a table. The chosen option carries a check mark and status options carry their dot. Arrow keys, Home, End and Page keys move; typing jumps to the first matching label; Enter or Space chooses; Escape closes and returns focus; Tab chooses and moves on, like a native select; a click outside closes. Lists of more than twelve options open with a search box that filters by label and says No matches. Forms use the full field, filter bars the compact pill, table rows the borderless inline form. |
| Disclosure | An accordion row (`components/ui/Disclosure`): a hairline above, the title at the left in body size, a short summary in secondary text at the right (truncated, never wrapping the row), a right chevron that turns down as it opens, the row-hover fill on hover. The button sits in a heading and carries `aria-expanded` and `aria-controls`; the body opens in place by `grid-template-rows` over 0.3 s and is inert while folded. A button that acts on the row (Accept all supported) sits beside it, outside it. Nothing is ever removed to save space: it folds into a row like this |
| Marks | A tick is a straight polyline with mitred joins (`CheckMark`), a cross two straight strokes (`CrossMark`); never the ✓ glyph or a rounded hand-drawn check. Ticks take the ok colour and crosses the bad colour where they mean present or missing, and the word is read after a pause |
| Practice switcher | At the top of the sidebar, only for a person in two or more practices: the current practice's name with a downward chevron (its initials in a small tile when the sidebar is collapsed) opens a menu of the practice names with the current one checked. Focus starts on the current practice; arrow keys move, Enter chooses, Escape or Tab closes and returns focus. Choosing another practice reloads the app on that practice's home. |
| Date picker | A text field showing the day as the app writes it (27 Nov 2026) with a calendar button. Typed days are read day first (27/11/2026), as ISO or in the written form; a day that cannot be read or lies outside the allowed range turns the field red when it loses focus and is not passed on. The calendar starts weeks on Monday, rings today, fills the chosen day in dark, disables days outside the range, and offers month and year lists and Today. Arrows move by day and week, Page Up and Page Down by month (with Shift by year), Home and End to the ends of the week, Enter picks, Escape closes; focus returns to the calendar button. A date range keeps its end on or after its start. |

## Navigation

The sidebar holds one entry per area a role works in ([0041](decisions/0041-streamlined-navigation-and-first-day.md)).
Pages that belong together are tabs of one entry, not entries of their own.

| Rule | How |
|---|---|
| Entries | Admin: Today, Inbox, Upload notes, Review queue, Compliance, Billing, Insights, Settings. Compliance: Today, Inbox, Upload notes, Review queue, Compliance, Insights. Coder and CDI: Today, Inbox, Upload notes, Review queue. Biller: Today, Inbox, Upload notes, Billing. Viewer: Today, Upload notes, Insights. Every staff role uploads ([0064](decisions/0064-everyone-uploads.md)). Provider: My notes, Inbox, and an account menu of Account, Appearance and Sign out only ([0089](decisions/0089-provider-accounts.md)). HQ: Overview, Practices, Organizations, Spend, Usage, Activity log, Demo requests, Team, Security. The practice switcher, search and Help are not entries (`components/shared/sidebar/navItems.ts`) |
| Area tabs | Billing (Ready to bill, Remittances), Insights (Overview, Quality, Access log, Usage) and Settings (Setup, Team, Plan, Security) show a tab row above the page, drawn like a segmented control (`components/ui/Tabs`). Each tab is its own address; arrow keys, Home and End move focus and Enter or Space opens a tab, so arrowing never loads a page. A role sees only the tabs it may open, the entry opens the first of them, and an area with one tab shows no row |
| Account menu | The person's name and role at the foot of the sidebar (the avatar when collapsed) opens a menu: Account (signed-in devices, recovery codes, appearance, the daily email and the practices), Appearance (the Account page at its Appearance panel), each practice with the role and the current one checked (choosing one switches), Leave for each practice (confirmed in a dialog), New practice, each organization the person administers, Take the tour and Sign out. A billing-only session offers each organization's Plan and Sign out |
| Today | The one primary button follows the role: Start reviewing (a coder's own next note, else an unassigned one, else My work), Send questions (the Questions to send view), Review compliance, Start billing; an admin gets Start reviewing once the practice has notes. Open blind coding assigned to the person is listed under Assigned to you, with a link to Training. Being read lists the six batches uploaded most recently in the last three days, newest first, then one row summing the rest (742 more uploads, the share read, All uploads to Upload notes). Under By visit level, Checks: for admins Level correct this week as text ("82%", "41 of 50 visit levels", or "No visit levels read yet"), then for admins, coders and compliance a tile per sampled group, "Level correct samples to check" with the group's dot, opening the queue on that group, and for admins Waiting on provider more than 2 days, opening Waiting on provider with Asked: More than 2 days. The row shows nothing while it loads or when the role has no figure, and its error with Try again ([0098](decisions/0098-today-checks-and-least-certain-samples.md)) |
| First steps | Until every step is done, an admin's Today starts with Get set up: providers (Import CSV, Add provider), payors (Add payor), the features as switches with Save features, Invite people (one form with a row per person), Use recommended (two-step for every role, sign-out after 7 days without use, the access log kept 7 years) and Choose a plan. Each step's name links to its place in Settings and carries the setup marker; the next open step holds the primary button while the practice has no notes. Hide appears once providers are in |
| Single sign-on | One panel, the same for a practice (Settings → Security, admins) and an organization (its Single sign-on tab): Bodha's Entity ID and Reply URL as selectable code with Download metadata; the identity provider from a metadata file or URL with its certificates, each with its expiry and Remove; the verified domains, the break-glass admins and the switches as switch rows; Save, Turn off (confirmed) and Test sign-in, whose result lists what arrived. On the sign-in page an email whose domain requires single sign-on hides the password field and turns Continue into Continue with single sign-on, with Use a password below for break-glass admins; an optional domain adds a second Continue with single sign-on button |
| Forms | A field's optional marker is read after a pause ("NPI, optional"). The provider dialog shows name, credential, NPI, usual place, usual payor (while the practice lists payors), email and the Active switch; specialty, questions by text and credentialing sit behind More, which opens by itself when one of its fields needs fixing. Each provider row has Edit and Remove (plain); Remove confirms in a dialog that says a provider with notes is made inactive instead, and the outcome shows as an ok alert above the table. The count beside the title counts active providers; inactive ones are listed last |
| Provider sign-in | The providers table has a Sign-in column: Invited (warn dot) or Signs in (ok dot), then Invite to sign in (plain, small) for an active provider with an email and no sign-in, Resend invite while invited, Reset two-step while signing in, and Remove sign-in (plain, small), which confirms in a dialog. When the account's email is not the row's, a secondary footnote line below reads "Different sign-in email: elena@varga.example.com" (admins only). Each outcome is a toast |
| Repeat visits | Setup's Features, below Review workflow ([0091](decisions/0091-repeat-visit-windows.md)): a panel titled Repeat visits with one row per window, on one line: two compact number fields (`NumberInput`, 4 rem) read as "3 visits within 7 days" (named "Visits, window 1" and "Days, window 1") and Remove (plain, small) at the right; on a narrow screen Remove wraps below, then "7 days" below "3 visits within", never a field on a line of its own ([0107](decisions/0107-batch-void-sample-presets-and-window-rows.md)); Add window (secondary, small, disabled at five); Specialties not checked as a three-row text area with one name per line; Include hospital rounds as a switch row with its label on the left; Copied text window as a row with its label on the left and the saved days ("90 days") in secondary text on the right ([0099](decisions/0099-copied-text-window-follows-repeat-visits.md)), changing only once a save answers; Save (secondary) at the foot with a Saved status. A field's problem shows below its row in the bad text colour once it holds a value or loses focus ("2 to 50 visits", "1 to 365 days", "Another window has these days"), and Save stays off until every row is valid. With no rows the panel reads "Repeat visits are not checked" in secondary text |

## Upload notes

Files chosen or dropped anywhere land on the upload screen ([0059](decisions/0059-payer-known-when-the-note-is-read.md)).

| Rule | How |
|---|---|
| Drop area | Every staff role uploads. The screen opens on a panel holding a tall drop area with a 1.5px dashed outline in the field border colour (the outline colour on hover) on the page colour: the upload mark in a raised circle, "Drop visit notes here" as a title, "PDF or Word (.docx), as many as you like" in secondary text and Choose files as the primary (`.pdf` and `.docx` only, [0068](decisions/0068-word-notes.md)); on touch screens the drop line is hidden and the button stays. Once files are added, a slim strip with the same outline, the mark, "Drop more PDF or Word notes here" and Add files (secondary) sits below the table. An empty queue offers Upload notes ([0064](decisions/0064-everyone-uploads.md)) |
| All files | One panel: Provider for all, Date of service for all, Place of service for all, Payor for all with its Recommended marker (read after a pause, like optional), and Visit type. A field whose files differ shows Several |
| Defaults | A practice with one provider gives every file that provider and its usual payor before page one is read; the place waits for page one. After page one, a field page one says nothing about takes the value more than half the files state (read or chosen, never guessed) and none contradicts, and shows Check; else the place is the provider's usual place, with Check when it differs from the place most files state. Guesses are kept per field: changing a field clears only its Check, and choosing a provider never replaces a place page one read or a person chose ([0092](decisions/0092-upload-guesses.md)). The visit type follows the billed E/M code (new patient 99202 to 99205, 99341 to 99345, 99381 to 99387; established 99211 to 99215, 99347 to 99350, 99391 to 99397) on page one and on every edit of the codes, until someone picks one. Confirm all N appears after the counts when two or more placed rows show Check |
| Files | Columns: Patient (name, then the file name in caption), Provider, Date of service, Place with Payor under it, Billed codes with Visit type under them, Status (the dot, then Keep, Confirm and Remove). Each control sits in a fixed-width column, so the table fits beside the sidebar on a 1,366 px screen; narrower, it scrolls inside its own region. The counts above the table are not live; a hidden polite region announces them a second after they settle. While page one is read the neutral dot says how many files are left (Reading 3,750 files). A file the server refuses on page one keeps its row: Left out (bad dot) as its status, the reason in bad text across the four editable columns, and only Remove; it is never sent, and the counts add "1 left out" (bad). The warn alert "3 files could not be read" counts the rows still in the table whose page one failed. Fifty files a page, with the shared Pager (1–50 of 5,000, Previous, Next) at the right of the counts; one page shows no Pager ([0101](decisions/0101-large-uploads.md)) |
| Bar | The sticky bar holds the count ready (rows to place, check or fix are not ready), a warn line "2 files need a provider, date and place", a warn line "1 file to check" and a bad line for codes to fix while anything blocks, Show (text) that opens the page holding the first such row, scrolls to it and focuses the field holding it back (the missing provider, date or place, the billed codes, or the first field to check), and Start reading as the large primary, which stays off until every row to check is confirmed. After the upload, Upload complete, a level-2 heading above the alerts, takes the focus ([0101](decisions/0101-large-uploads.md)); a single batch offers Open in the review queue as the primary, more batches Go to Today; when every file was already uploaded only Upload more is offered, as the primary. More than five already uploaded or skipped files are counted, not named |
| Sending | While the notes go, one panel replaces the screen: Sending notes as a level-2 heading that takes the focus, 1,250 of 5,000 sent in secondary text at the right and a progress bar labelled Notes sent. Closing or reloading the page asks first (the browser's prompt), and a link to another page of the app asks "Stop sending notes and leave this page?"; leaving stops the sending. When sending stops, the table returns without the sent rows, an ok alert says how many are being read, the bar shows the reason in bad text and takes the focus, and Start reading sends the rest, the panel counting on from the notes already sent (1,250 of 5,000, not 0 of 3,750). A request of one file too large for the server reads "scan.pdf is too large to upload" |
| Payor | Shown only while the practice lists active payors. Each file row has a Payer list under Place: None, then the payers; a payer page 1 names without enough confidence sits first under Suggested, the rest under All payers. A payer page 1 names clearly, else the provider's usual payer, fills the row as the usual place does. A missing payer never blocks Start reading and never marks a row to check |
| Read again | In note review, a ready note whose payer changed in a way that alters the read shows Read again with this payer (secondary) beside the payer list; it never reads again by itself |
| Recent uploads | A panel below the drop area: Uploaded, Provider (a link into the queue for those who can open it), Date of service, Place, By, Notes and Status. For an admin each row ends in a `···` menu ("Actions for Elena Varga, 25 Nov"): Open in the review queue, and Void batch… in the bad text colour. It opens a dialog "Void the batch of 25 Nov?" with "Elena Varga · 2 notes · uploaded 9 Dec by Casey Coder" under the title, a Reason group of three option rows (Uploaded by mistake, chosen, Wrong provider or date, Uploaded twice), Cancel and Void 2 notes as the primary. After it, an ok alert above the table counts the notes voided ("2 notes voided") and a warn alert counts each kind left alone ("1 note has an open provider request and was not voided", "1 note is being read and was not voided"); a batch with nothing left leaves the list ([0107](decisions/0107-batch-void-sample-presets-and-window-rows.md)) |

## Feedback and flow

A reversible action (approve, approve all) happens at once and offers Undo in a toast at the bottom
for eight seconds; a confirmation dialog is kept for destructive actions only (void, close or purge, replace a PDF,
block). Loads that fill a screen show a skeleton of its layout; small panels keep the spinner. In
note review the finding that `y` and `n` act on carries a dark bar at its left edge, and focus moves
to the next finding after each decision, then to Approve. Form fields are checked when they lose
focus, not only on submit. A button whose action is pending shows its spinner, looks disabled and ignores
presses, but keeps focus; a dialog gives focus back to what opened it when it closes.

## Figures

A figure on a dashboard opens the records it counts ([0058](decisions/0058-figures-open-their-records.md)).

| Rule | How |
|---|---|
| Link | `StatCell` with an `href`: the whole cell is the link, named by every word it shows with pauses ("Organizations, 3"; "Waiting, 12, 3 reading now"); the row-hover background on hover and an inset focus ring. The figure keeps the label colour: no purple, underline or chevron. Today's lanes are the same cells, larger, with the lane's dot |
| Destination | A list that already exists, with its filter in the address, counted by the same query: HQ Organizations to `/hq/organizations`, Practices to `/hq/practices?status=live` (Live is active or trial), Model cost this month to `/hq/spend` for the month so far; each Today lane to its queue lane (Compliance to `/compliance` for those who can open it); each samples-to-check tile to `/queue?group=`, Waiting on provider more than 2 days to `/queue?lane=provider&reason=waiting_on_provider&long_wait=1`; Ready to bill to `/billing`, Exported today to `/billing?show=today` |
| Plain | Rates, medians, money estimates, figures over a rolling window, an Insights period or a whole organization, totals of the table right below, and any figure whose list the viewer's role cannot open stay text; so does every figure in a billing-only session |

## Note review

Four tabs replace the one findings list ([0104](decisions/0104-note-review-in-four-tabs.md)); the note and the findings each scroll on their own.

| Rule | How |
|---|---|
| Layout | Below the top bar, the patient header: the name as a title over a secondary line of facts with the note's status dot and the due dot, the note tools at the right, then the status banner and the sample bar when there is one. Below it the Visit note (on the muted panel colour) and the findings (on the surface) sit side by side with a hairline between, filling the window above the claim bar; each scrolls on its own and the page does not. Narrower than 1,024 px they stack, the note first, and the page scrolls. The claim bar stays pinned at the bottom. No summary card sits above the note |
| Tabs | A tab row drawn as a segmented control at the top of the findings: Overview, CDI with the count of specificity gaps and code links, Audit readiness with the compliance score, Questions with the count of questions, and History (plain) at the right. A tab shows only when it has something (Overview always) or is the one chosen. The tab lives in `?tab=` (none for Overview). Old links open on the nearest tab: `filter=changes`, `filter=hcc`, `tab=codes` and `tab=hcc` on Overview; `filter=guidance` and `tab=wording` on CDI; `filter=audit`, `filter=risk` and `tab=risk` on Audit readiness; `filter=questions` on Questions. A tab's content rises in when it changes |
| Overview | "Suggested code" as a small uppercase label over the suggested code in display numerals (tabular, semibold), "Billed 99214" with the code struck at the right and the estimated difference under it ("-$40.42 est."), then one status line: the verdict's dot and word (Billed higher, Billed lower, Level correct, Could not confirm) and the decision making ("Low decision making", or the documented minutes when time sets the level). A level Bodha could not confirm shows "Billed code" over the billed code and suggests nothing. Then the ladder of the visit's family, from the note detail's `visit_ladder`, captioned with the family's name: every code of the family as a dot over its code, the suggested code filled in ink with a soft halo, the billed code ringed in the verdict's colour, the two joined by an ink line that draws in; each is named Suggested, Billed, or Billed and suggested. Then Problems, Data and Risk as four-step meters (Straightforward, Low, Moderate, High): the note's level filled in ink, the step the billed level needs outlined in red while short, and "Low · needs Moderate" or "Moderate · met" beside. Then Evidence in the note: the visit finding's quotes in body text with their highlight; one marks its quote in the note and scrolls to it. Then Details |
| Details | Every section of the earlier list as an accordion row (`Disclosure`) with a short summary at the right, folded by default, in this order: Visit level (the verdict; open: the element table, "To support 99309 the note needs one of:", the rail, what was not found and what did not count), Changes (one change as "99214 → 99213", else "3 changes"; open: the change rows with their decisions, reasons, wording, Why and comments), Suggested assessment and plan (Written by Bodha), Claim checks (the one edit, "3 claim edits" or No claim edits), Guidance (the CDI guidance), Risk adjustment ("Documented 1.234"; scores, categories and the suspected conditions with their decisions), Quality measures ("2 of 3 met"), Same day (the day's flags or No same-day issues; only when the day has another note or a flag), Supported codes (the codes, or an Accepted dot; Accept all supported sits beside the row's button, so it works folded), Billed codes (the codes; `e` opens it and edits). A row holding something that blocks approval (a missing override reason, an item to decide again, a billed code Bodha could not confirm) or a change nobody has decided opens by itself with a Needs decision dot, and stays open after the decision. Keyboard navigation, Show in findings and `e` open the row they lead into |
| CDI | Medical necessity first: a tinted circle with a straight tick or cross and "Met" or "Not met" in display type, from the audit's Medical necessity standard and Not met whenever the read names a No medical necessity risk; the standard's note under it and the CDI score at the right. Then MEAT, one line per condition the diagnosis findings rate: a straight tick and MEAT met (supported or needs specificity), a cross and MEAT not met (unsupported), a dash and Uncertain diagnosis (suspected), or a dash and Not rated where no rating is stored; the name, the code chip, the stored MEAT sentence and the quotes. Then Specificity gaps (each a row: the code change and the finding, the priority at the right; open: the rationale, the quote, the recommendation and the suggested wording) and Code linking (each a row: the diagnosis; open: the suggestion and what it rests on). A section with nothing is hidden. Monitor, Evaluate, Assess and Treat are not ticked one by one: the reading stores one MEAT sentence and a status per diagnosis ([0104](decisions/0104-note-review-in-four-tabs.md)) |
| Audit readiness | The compliance score as a ring that draws in (named "Audit readiness 94 of 100"), the highest audit risk beside it ("Critical risk · 2" with its dot, or No audit risk) over "2 findings · 7 of 8 required elements", the audit summary under them. Then Required elements, each with a straight tick in the ok colour or a cross in the bad colour, the deficiency at the right (warn beside a tick, bad beside a cross), the state read after a pause. Then Findings and risk areas: audit risks by severity before the audit's own findings, each a row with its severity dot at the right; a critical risk while compliance holds the note opens with Needs decision. Then Coding checks ("5 of 6 pass") and CMS documentation ("6 of 7 meet") as rows of ticks, crosses and warning dashes |
| Questions | "2 of 3 will be asked" as the small heading, then each question as a card with a hairline border: the question, the Ask / Skip toggle at the right (a pill pair, each with a straight tick or cross, the chosen one filled in ink; a billed diagnosis's question offers Keep and its code in place of Skip), the kind ("Visit level · Data", or the finding's status) with the quote check, the reason, the quotes, then Answer choices folded with their count, and Comment. A skipped card takes the row-hover fill and its question the secondary colour. Then Ask for addendum · 2 (secondary) and Sent to the provider |
| Wording | Suggested wording sits under the finding whose code it rewords: the note's words, the recommendation and the wording in a muted figure |
| Evidence | Every finding row except the visit level (the Overview lists its quotes) shows "Evidence in the note": each quote as a small text button tinted with the same highlight colour the sentence has in the note; it marks the quote in the note and scrolls to it |
| Highlights | Every highlighted sentence in the note belongs to a finding the chosen tab shows; nothing else is highlighted. Overlapping quotes merge into one highlight that keeps every finding. A highlight is a button (Tab, Enter or Space): it opens a small card beside the words, 22.5 rem wide at most, with each finding's title, its status dot, three lines of its reasoning and Show in findings (secondary), which opens the row that holds the finding, scrolls it to the middle and focuses it. Escape, a click outside or a scroll closes the card |
| PDF view | The Visit note opens on the original PDF ([0090](decisions/0090-original-pdf-in-note-review.md)); a small Text / PDF segmented control beside the legend switches, and the device keeps the choice. A row under the header: zoom out and zoom in (plain, small) around the percent, Fit width (pressed by default), "Page 3 of 5" in secondary text and Open in new tab (secondary, small) at the end. White pages with the panel shadow on the page colour, scrolling in a focusable region as tall as the note column allows on a wide screen. Highlights are translucent boxes with the tone's underline, as in the text; the first box of each is the button (named by the quoted words, Tab, Enter or Space) that opens the same card, and any line of it opens the card beside that line. The focused quote rings in solid ink just outside its box and keyboard focus in dashed ink further out. A quote the PDF holds only in pieces (two columns, a table, a page break with a header between) is drawn in part ([0105](decisions/0105-quotes-placed-in-part-on-the-pdf.md)): each run of at least four of its words, together two fifths of the quote or more, gets the tone's tint and underline with a dashed line in the tone's colour along its top, and its button is named by its words and ", part of the quote"; it opens the same card. Quotes the PDF cannot place even in part are counted under the row ("2 quotes could not be placed on the PDF", or "... and 3 were placed in part" when some were), the first three each a text button that opens the Text view at it and any more behind "Show all 5"; Show in the note for such a quote opens the Text view at it too. A scanned page (under 100 characters of its own text) takes its words from the reading of its image when there is one ([0096](decisions/0096-highlights-on-scanned-pdfs.md)), and its highlights look and behave as on any page; a PDF still under 100 characters of text says "This PDF is a scan, so highlights show in Text view". A page that cannot be read says "This page could not be shown" in its place. Addenda follow the PDF as in the text. A PDF that cannot be shown leaves the Text view with an alert |
| Suggested assessment and plan | The Details row of that name (shown only when the reading has one): "Written by Bodha, not in the note" in secondary text, the text in a dashed box on the page colour as the model wrote it, line breaks kept, each bracketed placeholder in a warn highlight (screen readers hear "Missing:" before it), then Copy (secondary, small) and a Copied or Could not copy status |
| Same day | The Details row of that name: the day's flags as dots and words with its line of facts, then "2 other notes that day" as a text button that unfolds the list |
| Visit level colours | Level correct green, Billed higher red, Billed lower orange, Could not confirm grey: the dot of the Overview's status line, the ring of the billed code on the ladder, and the Visit level row |
| History | History (plain) at the end of the tab row opens a drawer from the right, full height, at most 37.5 rem wide and the full width on a phone, with Close (plain); Escape closes it. `?history=1` and the old `?tab=history` open it |
| Returned | A note compliance returned shows a warn alert, "Returned by Jordan Diaz: Level not supported · …"; each item to decide again is listed first with a Decide again dot and no choice selected until it is decided |
| Keyboard | `j` and `k` or the down and up arrows move the bar between the findings with a choice on the tab shown (Overview: the changes, then the suspected conditions; Questions: the questions), opening a folded row as they reach it, and past the last one to Approve (the arrows only while focus is in the list or on the page; decision segments move with left and right); `y` and `n` decide the barred finding wherever it sits (on Questions, ask and skip); Shift+Y accepts all supported; `e` opens Billed codes on the Overview and edits them, and Enter saves, moving to the reasons first when none is chosen (a digit picks one, Enter saves); Shift+J and Shift+K open the next and previous note; `a` and `q` are unchanged. The tab row takes the left and right arrows, Home and End |
| Claim bar | A coder sees Flag for compliance (danger), Approve and Ask for addendum, which counts the questions ticked to ask ("Ask for addendum · 2"); with Bodha's questions open Ask for addendum is the primary and Approve reads Approve without asking. Compliance sees Keep the billed level (plain), Ask for addendum (secondary) and Confirm (primary). On the Compliance list Ask for addendum is a link that opens the note with the ask dialog (`?ask=1`) |
| Ask dialog | Bodha's questions with a tick and their wording, then the questions written by the person, each a two-line field with a quote list (No quote, the findings' evidence, the text selected in the note before the dialog opened) and Remove (text button), and Add a question (plain, small) up to five; Send counts both. With no question from Bodha it opens with one empty written question. The provider sees a written question with one answer field and no choices |
| Requests sent | On Questions, under Sent to the provider. Each request: its status dot and word, then one secondary line of what happened (Emails or Emailed and the time, the reminders and the last one, Not opened yet, Opened, or Opened and verified (through the link and its code, or signed in), Answer by and the deadline, extended). Remind (secondary, small) reads Remind after and the time and is disabled within a day of the last email; Remind and extend 2 days and Cancel request are plain; an expired request offers Ask again ([0082](decisions/0082-provider-requests-that-respect-the-provider.md)) |
| Rail | When a check lowered Bodha's own reading of the note (`detail.rail`), the Visit level row says so in one secondary line: "Bodha's reading of the note gave 99310, above what the verified decision making supports" (or the verified total time, or "; the billed-code review lowered it") ([0103](decisions/0103-small-items-of-6-december.md)). Staff only |
| Why | Every finding that suggests a code (visit level, diagnosis, modifier, add-on) has a Why row that unfolds a compact panel: the rules with their source and section (the source a link), the quotes (buttons that mark them in the note), the alternatives with why each lost, and what would change it. Folded by default; Comment is a row of the same kind |
| After the work | Approving the last note of a lane opens the queue on the next lane with work the person can do; a compliance decision made inside a note goes back to Compliance. Ask for addendum is hidden while a sent request covers the open questions; sending it from compliance goes back to Compliance |
| Flagged providers | A panel on Compliance below the notes, with the Month menu Insights uses (`components/shared/month-picker`, `?month=`). One row per provider with a flagged note in the month, most flagged first: the name, a secondary line "25 visits · 4 billed too high · 1 billed too low · 2 high risk" and a red dot with "3 flagged". The row is a button with a chevron that unfolds the flagged notes, indented: patient, "Seen 12 Nov 2026 · flagged by Casey Coder", the flag reason in the soft label colour, and the note's status dot; each is a link to the note. No flagged provider shows "No flagged notes in this month" |
| Copied text | A panel on Compliance below Flagged providers, following the same Month menu ([0083](decisions/0083-copied-text-across-notes.md)), with the practice's window ("90-day window") in secondary text before the menu ([0099](decisions/0099-copied-text-window-follows-repeat-visits.md)). One row per provider with a pattern or an outside AI note: the name, a secondary line "8 notes" when they have patterns, an orange dot with "3 patterns" and another with "2 outside AI notes", each shown only when there are some ([0100](decisions/0100-notes-from-outside-ai-tools.md)). The row unfolds the patterns, indented, then the outside AI notes as note rows (patient, "Seen 4 Nov", the note's status dot, each a link): the section ("Assessment and plan") and "8 notes · 6 patients · 3 Nov – 28 Nov". A pattern unfolds the passage in a muted figure, the notes that hold it (patient, "Seen 3 Nov", the note's status dot, each a link) and Mark as approved template (secondary, small), which becomes an "Approved template" dot. No pattern shows "No copied text in this month". In the note, a copied-text audit risk marks its passage in the warn highlight |
| Pattern risks | An audit risk Bodha found across notes or in how the note was written names its source in small secondary text above its title: Copied text, Repeat visits ("Seen 4 times in 7 days for R42 with the same plan", [0091](decisions/0091-repeat-visit-windows.md)) or Outside AI tool ("Signs this note was drafted in an outside AI tool", [0100](decisions/0100-notes-from-outside-ai-tools.md)). All mark their lines in the warn highlight and sit with the other audit risks by severity on Audit readiness |

Text meets WCAG 2.2 AA contrast (4.5:1) on every surface, including the sidebar. Apple's lighter
tertiary grey (#86868B) reaches only 3.2:1 on the sidebar, so it is used for decoration such as focus
rings, never for text. Key hints on grey fills use the soft label colour. Every control is at least
24 px in both directions or spaced so (WCAG 2.5.8), and a control's accessible name contains its
visible words: avatar initials are drawn from `data-initials` by CSS, so they are not part of the text
a speech user reads out. The browser journeys run axe on every page they open and fail on serious or
critical violations ([0050](decisions/0050-browser-journeys-and-production-canary.md)); the accessibility
sweep visits every screen for every role that can open it, in light, dark and Larger text, and checks
keyboard reach, the focus indicator and dialog focus as well ([0062](decisions/0062-accessibility-sweep-of-every-screen.md);
how it runs: [ARCHITECTURE.md](ARCHITECTURE.md#browser-journeys-and-the-production-canary)).

## Visit-level groups and sampled approval

[0088](decisions/0088-colour-groups-sampling-and-provider-level-steps.md).

| Rule | How |
|---|---|
| Colours | Level correct green (`ok`), Billed lower orange (`warn`), Billed higher red (`bad`), always with the word beside the dot. Queue rows show the group under the status; the queue's Visit level filter lists each group with its count and dot; Today adds a By visit level row of three tiles, each opening the queue filtered to it |
| Round panel | Shown in the queue when Visit level is Level correct or Billed lower: the group as a coloured title, a secondary line ("12 notes waiting · 5% are sampled", "3 of 6 sampled notes checked, of 40 in the round", "The sample passed. 40 notes can be approved together" or "Sampling is off for this level"), Draw a sample (secondary) when there is none, Approve N notes (primary) once it passed ("Approve next 200 of 450" when one click approves only part), after a click an ok alert ("38 notes approved · 2 left for review one by one · more to approve"), a warn alert "The sample missed; these notes go back for one-by-one review" while the group's last round ended, and one row per sampled note: the patient as a link, provider and date in secondary text, and Bodha is right (secondary) and Not right (plain), or the result as a dot |
| Sample check | On a sampled note, a bar under the patient header: "In the level correct sample" with its dot and the same two buttons, or the result |
| Claim bar line | When approving will ask the provider, a secondary line under the claim says so: "Approving asks the provider to accept 99214 or add an addendum. The claim waits for the answer." A provider with no email or phone on file is never promised a question: no line for a lower level, and "The provider has no email or phone on file to approve 99214." for a higher one |
| Settings | Features holds a Review workflow panel: two switch rows (accept a lower level, approve a higher level), then a row each for Sample of level-correct notes and Sample of billed-lower notes with the name on the left and a segmented control 2% · 5% · 10% · Other on the right; Other (chosen by itself when the stored share is not a preset) shows a compact number field and "%" beside the control. Pass mark is a row with the compact field and "%". A range error sits below its row; Save is on only for a valid change ([0107](decisions/0107-batch-void-sample-presets-and-window-rows.md)) |
| Round agreement | On Quality's Blind audits view, a Sampled rounds panel below the audits ([0093](decisions/0093-provider-answers-round-agreement-and-remind-all.md)): From and To date pickers as filter pills in the header (the 90 days to today by default, `?rounds_from=&rounds_to=`), then one row per sampled group with its dot and word, Rounds drawn, Samples checked, Right and Not right as counts, and Agreement with its 95% interval ("90% (74.4%–96.5%)"). No round in the dates reads "No sampled rounds in these dates" |
| Provider answers | Insights' Providers table adds Accepted the lower level, Added an addendum, Approved the higher level and Kept the billed level after Billed too low. With fourteen columns the table scrolls sideways inside its panel and the Provider column stays pinned at the left on the surface colour |
| Remind all | In the queue's Waiting on provider view an Asked filter pill offers Any time and More than 2 days (`?long_wait=1`, cleared when the lane changes). Rows waiting on the provider can be ticked; when every ticked row waits on the provider the selection bar adds Remind N (secondary). The outcome shows as an ok alert above the table: "3 reminded · 2 skipped" |

## Claims to the clearinghouse

Shown only once the practice has a clearinghouse ([0051](decisions/0051-clearinghouse-837p.md)); without
one, Ready to bill looks as before.

| Rule | How |
|---|---|
| Actions | SFTP: Send N claims is the one primary, Download 837P and Export claim lines are secondary. Portal upload: Download 837P is the primary. Both act on the page's rows that are ready, or rejected or not delivered with nothing missing |
| Claim column | A dot and a word: Missing information (warn), Ready, Sending, Sent, Accepted (ok), Rejected and Not delivered (bad), with the first reason or up to three missing items as one secondary line ("Charge for 99214, Payer ID and 2 more"). Details (plain) opens the claim details |
| Claim details | A dialog: the name as read on the note as its subtitle, patient fields, relationship (Self, Spouse, Child, Other) with the subscriber's name only when not Self, member ID and group number, a payer select only while the payer is missing, what is still missing above the form, Save (primary) |
| Claim files | A panel under the table: each file's name, claims, total, delivery and acknowledgment counts with Download (secondary), and Upload response (secondary) |
| Locked check | In Setup's Checks and the first-day checklist, a check outside the practice's service tier shows its toggle off and disabled, its label in secondary, and the tier that includes it as a small chip before the toggle; the switch's name adds ", in the Complete tier". HQ's Plan & renewal tab shows the service tier as a stat grid with Change tier (secondary) opening a dialog with Tier and Rate per chart in cents |
| Setup | Clearinghouse: identity fields, Test or Production as a segmented control, Portal upload or SFTP; for SFTP the host, user name, password or private key (empty after saving, "Saved" as its placeholder) and folders, Read host key (secondary) showing the fingerprint to accept, Save (primary), Test connection (secondary), Remove (danger, confirmed). Payments: a charges table with Add charge and Import CSV |

## Signatures

| Rule | How |
|---|---|
| Capture | A segmented control (Draw, Type, Upload), the Full name field, then a 5:2 white frame: the pad, the typed name, or the photo. Undo and Clear are plain buttons under the pad. Continue (primary) checks the image; the preview then offers Redo (plain) and Adopt signature (primary). No helper sentence |
| Type | The one place another face appears: the typed name is drawn in the system script font (`--font-signature`), because it stands for handwriting. Every label around it stays in the system font |
| Keyboard | The segmented control is the first stop; arrows reach Type, so a person can sign with the keyboard alone |
| First approval | Approving without an adopted signature opens Add your signature in a dialog; adopting it finishes the approval with no other click. Later approvals look exactly as before |
| Account page | A Signature panel shows the adopted signature with Replace (secondary), which opens the same dialog |
| Secure link | The provider's signature sits once in the signing panel below every note, above the confirmation box, with Remember my signature for this practice; Sign N addenda (Sign and add to note for one) is the only primary; a level change keeps its own Send |
| Verify page | `/verify`: the large title, a code field with Verify (primary), then a panel with Seal verified or Seal does not match as a dot and a word, what no longer matches, the facts as a list, and Check a PDF (secondary), answered with a dot and a word |

## Provider page

The secure link at `/respond`, built for a phone first ([0082](decisions/0082-provider-requests-that-respect-the-provider.md)).

| Rule | How |
|---|---|
| Opening | The practice name and how many visit notes wait, as one secondary line; any closed request as a centred secondary line (Answered on, Cancelled by the practice on, Expired on and the day). A link with nothing to verify for shows the large title This request is closed. and no button |
| Code | Verify it's you, Send code (primary), the six digit boxes, Remember this device for 30 days as a checkbox, not ticked, Verify (primary) and Send a new code (plain). A remembered device goes straight in |
| Notes | Every open request, one after another, each a region headed "Visit 25 Nov 2026" with the patient line, who asked, Answer by, Open PDF (secondary), What's missing, Your note folded in a disclosure, the questions (Belongs in and the quote in secondary text) and the Addendum preview |
| What's missing | A panel right under the request's heading, titled What's missing: each kind (Visit level, Medical necessity, Diagnosis detail, Other questions) as a small secondary heading with its lines in the label colour, the Short elements in plain words ("Results or records you reviewed") and the other kinds as counts ("Assessment and plan for 1 condition", "More detail for 1 diagnosis", "1 question"). Never a question's words, a diagnosis, a code, wording to paste, money or an audit label. No panel when nothing is missing ([0106](decisions/0106-whats-missing-for-the-provider.md)) |
| Questions | Folded by default under a full-width button "Questions · 2 to answer" ("All answered" once each has an answer) with a chevron and `aria-expanded`; open, the question cards follow. Nothing is removed |
| Preview | The late entry as the server wrote it, a Saved, Saving or Not saved status word, and Edit wording (text button), which turns the statements into a field with Use my answers (text button) |
| Signing | One panel after the last note; "1 note still needs answers" while any is unanswered; after signing, "2 addenda signed" and each addendum. Signed lists what was signed earlier on the same link; Forget this device (plain) closes the page |
| Visit level | A small ladder first: the family's levels from one below the lower code to one above the higher, on a grey line, the supported level a filled dark dot with "Supported", the billed level a ring with "Billed" (bad text for a lower level, warn for a higher one), the others small grey dots, the line between the two dark. Then the request's text and evidence, then the answers as radio options named with the codes: Accept 99214 and Add an addendum for a lower level, Approve 99215 and Keep 99214 for a higher one; an optional Comment, the signature, the confirmation box and Send. When only Accept is offered (after one addendum, or 99310 supported as 99309) there is no radio and the button reads Accept 99309 ([0106](decisions/0106-whats-missing-for-the-provider.md)). After Add an addendum the page reloads with the questions ([0088](decisions/0088-colour-groups-sampling-and-provider-level-steps.md)) |

## My notes

A provider who signs in ([0089](decisions/0089-provider-accounts.md)) works in the app shell like everyone
else, with no tour and no search.

| Rule | How |
|---|---|
| Home | `/my-notes`: the large title My notes with the practice name in secondary text, then three panels: Needs you and Waiting, each headed with its count in tertiary, and a stat cell Done this month (the count, "Level correct" as its note; plain, not a link). Each row of the two lists is a link with a chevron: "Visit 25 Nov 2026" in the headline weight, the patient line in secondary text, what is asked (2 questions, Visit level) or Being read again, and a dot with Answer by and the deadline (warn) or Signed and the day (neutral). An empty list reads Nothing needs you or Nothing waiting in secondary text |
| Note | `/my-notes/{note}`, under the title Visit note with My notes (plain, small) back, across the full width: Your note on the left with the Text / PDF control (PDF first, the device keeps the choice) and the PDF view of note review, and the provider page's request cards on the right, each opening on What's missing, without their folded note and Open PDF (the toolbar's Open in new tab replaces it). The two wrap into one column, the note first, when both do not fit. Only the quotes the page shows are highlighted: the questions' quotes in warn, the visit-level rows' quotes in ok when Met and warn when Short; they are not buttons ([0097](decisions/0097-original-pdf-on-the-provider-note-page.md)). A level request adds a panel of rows Problems, Data, Risk and Time, each "Needs High · Note shows Moderate" in secondary text with Met or Short as a dot and the quotes below, before the answer form. No verdict word, money or audit risk appears |

## Tour

The first sign-in to each console opens a guided tour of every area the person's role can reach
([0039](decisions/0039-first-sign-in-tour.md)).

| Rule | How |
|---|---|
| Spotlight | The page dims with the scrim colour except a ring around the real element (its sidebar entry, the search action or the account menu on the person's name), padded 6 px with the field radius and a white 2 px outline. Each area's page opens behind its step |
| Card | White panel, 20 rem wide or the screen less 2 rem: "3 of 12", a headline title, one line of at most twelve words, Skip tour (plain) at the left and Back (secondary) and Next or Done (primary, the only purple) at the right. No helper copy beyond the line |
| Placement | Right of the target, else below, above or left, wherever the whole card fits with 16 px to spare; it never covers the target. With no room, or when a step has no element (welcome, note review), the card is centred over the dimmed page |
| Keyboard | Focus starts on Next and stays in the card; Right and Left move, Enter moves on, Escape skips. Each new step is read out with "highlighted" when an element is lit |
| Small screens | Below the sidebar breakpoint the menu opens first and the card sits below or above the entry |
| Motion | The ring and card slide with `transform` only under `motion-safe`; reduced motion jumps and scrolls without smoothing |
| Replay | "Take the tour" on Help and in the account menu |

## Motion and haptics

Motion explains what Bodha does: a reading beam, evidence inked like a marker, a struck code replaced by
the supported one, pages that land, wires that connect a sentence to its code. It never decorates a
control. Rules:

| Rule | How |
|---|---|
| Cheap to draw | only `transform`, `opacity`, `background-size` and `stroke-dashoffset` animate; no animation libraries. Two exceptions in the app: a `Disclosure` opens by `grid-template-rows` (0.3 s), and segments and tabs cross-fade their fill (0.2 s) ([0104](decisions/0104-note-review-in-four-tabs.md)) |
| Scroll without React | `ScrollStage` writes one `--p` (0 to 1) per section in a `requestAnimationFrame`; CSS derives every act from it. Modes: `enter` (the section rises into view), `pin` (a tall track scrolls past a sticky stage), `through` (a line at 85% of the viewport passes through the element, over at least 60% of the viewport: progress lines such as the workflow timeline) |
| Paused off screen | `MotionRoot` marks `[data-live]` elements with `data-onscreen`; infinite animations pause when false |
| Reveals | elements with `data-reveal` below the fold wait (`data-state="waiting"`) and ease in once seen; without JavaScript everything is visible |
| Reduced motion | the `motion-reduce` variant (Reduce motion On, or System when the system asks for less motion) shows every final state, unpins the story and lays its acts out as rows, and ends every transition and animation at once; Off lets the motion play even when the system asks for less, and the app adds none of its own |
| Pointer | parallax and the magnetic button follow fine pointers only |
| Haptics | `lib/haptics.ts`: `tap` (primary press), `select` (switch, in-page jump), `success` (approve). The Vibration API where it exists (Android); on touch devices without it, a hidden native switch is ticked, which iOS 18 answers with a system haptic. Only from a user gesture, never on scroll |

## Landing page

The public page at `/` (`features/landing`) follows the rules above with these additions.

| Rule | How |
|---|---|
| One primary | "Start free trial" is the only purple button in each region; "Request a demo" is secondary, and footer actions are text links |
| Product pictures | Mini screens are built from the app's own pieces (`CodeChip`, `CodeChange`, `StatusDot`) and plain shapes, hidden from assistive technology; every word in them still meets 4.5:1, since audits read hidden text too |
| Animating text | Text inside a looping picture moves by transform only; opacity loops are kept to shapes, so text is never caught half transparent |
| One dark band | The workflow timeline sits on the band colour (#1D1D1F, in both themes) with secondary text in #AEAEB2 (7.6:1); status colours keep their meaning there |
| Truthful figures | A figure is structural ("every suggested code checked against the official code set", "one in ten held") or computed from the visitor's inputs, as in the estimator, which shows its arithmetic and "Your numbers, not ours."; no customer counts, logos, testimonials, certifications or outcome statistics |
| Controls | Role tabs follow the WAI-ARIA tabs pattern (arrows, Home, End, one tab in the tab order); questions are buttons with `aria-expanded` inside level 3 headings; the estimator pairs each range with a labelled number field and names the allowed range beside an invalid value |
| Sample note | "Try it on a sample note." follows the story: three synthetic notes labelled Sample note (billed too high, billed too low with a missed add-on, HCC capture) as tabs, each reviewed by static data in the page, with no request and no model run. The billed codes sit above the findings and the claim below them, updating as each change is accepted, with Ready to approve once all are decided. The current finding carries the dark bar and its evidence is inked in the note, read to screen readers between "Evidence:" and "End of evidence"; after the last decision the note shows the evidence of every accepted change. Accept and Reject are toggle buttons; while focus is inside the review, `y` and `n` (the note review shortcuts) decide the finding that holds focus, else the current one, and focus moves to the next open finding. Start free trial closes the section |
| Pricing teaser | Before the questions: the trial, Complete priced per chart and Enterprise (Custom, rate arranged with Bodha), worded by `cardPrice` and `tierPrice` from the plan catalog, "No card needed" on the trial, and See all plans to `/pricing`. The server renders the catalog it loaded; without one, the browser fetches it, as on `/pricing` |
| Phones | Section links collapse behind a Sections button below 1024px; the brand, Sign in and Start free stay in the bar |

## Plans and pricing

| Rule | How |
|---|---|
| Plan cards | `TierCard` and `PlanCard` (both drawn by `CardFrame`) are shared by `/settings/plan` and `/pricing`: a tier card shows its name, the rate per chart in dollars and cents ("$0.20" over "per chart") and the checks it includes as a list; the trial and Enterprise cards show Free for the trial length, or Custom over "rate arranged with Bodha" and never a number, and their limits ([0074](decisions/0074-per-chart-billing.md), [0095](decisions/0095-two-plans.md)) |
| Choosing | On `/settings/plan` the cards are Complete and Enterprise, with no radios: one plan is on offer ([0095](decisions/0095-two-plans.md)). The current plan is marked with a dot; one primary "Subscribe" starts the checkout for Complete (or for the practice's own tier when Bodha arranged its rate); a practice still on Coding without a live subscription first sees a small "Service tier" segmented control (Coding, selected, and Complete), so it keeps its plan unless it moves; when PayPal is set up a small "Pay with" segmented control (Card, PayPal) sits before it. A subscriber sees "Manage billing", and a subscriber still on Coding also "Move to Complete" (secondary). An Enterprise practice sees its own rate on the Enterprise card, marked current, and one plain line says Bodha arranged it; other practices see Enterprise as Custom with a secondary "Contact sales". An organization's plan page shows the same cards and Subscribe pays for its combined practices |
| Status | The plan's standing is a dot and a word (Trial, Active, Payment due, Ending, Canceled, Ended; a plan HQ manages reads Active); usage reads `3 of 5`. What moves the standing: [ARCHITECTURE.md](ARCHITECTURE.md#plans-and-billing) |
| Banner | Admins see one inline alert at the top of the content for a trial's last days or a failed payment, with a link to `/settings/plan` and "Hide until tomorrow"; it is not shown on `/settings/plan` |
| Pricing page | `/pricing` uses the landing nav (section links point back to `/`) and the landing type scale; "Start free trial" is primary on the trial card only, secondary on the tier cards, and Enterprise opens the demo request. Plan and tier names and rates per chart arrive in the server's HTML with Product and Offer structured data for Complete (unit code C62, "per chart"; Enterprise has no price to list); when the server cannot reach the API, the cards load in the browser as before |

