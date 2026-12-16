# 0145 Upload, bulk audit, HQ and setup fixes from the audit of 17 December

Date: 2026-12-17

## Context

The whole-codebase audit of 17 December, and its second round on security and jobs, found faults in upload,
bulk audit, HQ, setup, sign-in, the provider's code entry and the shared controls, and places where the screens
departed from the owner's design rules or from DESIGN.md. This record keeps the calls those fixes made.

It amends [0113](0113-bulk-audit.md), whose open item said the U category of ICD-10-CM was not read as codes,
and [0094](0094-owner-calls-of-6-december.md), whose two-step setup named the authenticator apps in an
unfolded sentence.

## Decision

### Codes and exports

- **The U category is a diagnosis code shape.** `is_icd_shaped` on the server and `parseCodeList` in the
  browser accept a letter, a digit and an alphanumeric third character, so U07.1, U07.0 and U09.9 read as codes.
  A shape check is a machine-format parser, so it stays a pattern.
- **A CSV text cell never starts as a formula.** Every exported text cell that starts with `=`, `+`, `-`, `@`,
  a tab or a carriage return starts with an apostrophe, so a spreadsheet shows it as text. Numbers and empty
  cells are written as before.

### Upload

- **Leaving while notes are sent asks once, whatever the way out.** One guard
  (`components/shared/leave-guard`) marks the page's history entry, so the browser's Back asks "Stop sending notes
  and leave this page?" and staying keeps the page and asks again next time. A jump made in code (a note opened
  from search, an account menu page, the tour) asks through `mayLeave()`. Leaving stops the sending first.
- **Work stops with the page.** Reading page one and downloading from Google Drive stop when the page is left,
  Upload more is pressed or the row is removed: requests in flight are cancelled, none start, waits to try again
  end, and nothing is reported afterwards.
- **Dropped files stay where they were dropped.** A page that takes files (Upload notes, a project's upload, New
  project) keeps them; only a page that cannot take them opens Upload notes.
- **Focus stays in the file table.** After Keep, Upload anyway or Confirm, focus moves to the row's Remove; after
  Remove, or when a confirmed row leaves a project's files to check, to the next row's Remove, the one before from
  the last row, else the table; with no row left, to the page's main region.

### HQ

- **Activity is searched on the server.** `GET /api/hq/activity` takes `search` (the actor, action, detail or
  practice name, without case, wildcards taken literally) and a `limit` up to 5,000. Export reads every matching
  page at that limit and keeps the CSV and the "what changed" wording in one place in the browser. An entry
  recorded while an export runs can shift a page boundary; the log only grows, so the cost is at most a repeated
  row, never a lost one older than the export.
- **Read in 24 h counts reads.** It counts analyses that finished in the last 24 hours with recorded tokens. A
  billed-code edit or a repeat-visit refresh derives a new analysis without a model call and is not a read, so
  the failure share is taken against real reads.

### Bulk audit

- **The server counts the patients seen often.** A project's flags carry `patients`, from the same name and
  birth date grouping that finds the patients seen often, a provider's months pooled. One patient seen often in
  two months counts once; two patients of one name with different birth dates count twice. The browser no longer
  keys patients by the Latin letters of their names.

### Sign-in, single sign-on and the provider's code

- **Code boxes change one digit.** Typing over a box replaces only that digit, Backspace clears only its box and
  then the one before, and a paste fills from the box pasted into. The code is sent only on Verify, so Remember
  this device can be ticked first, in the order DESIGN.md gives.
- **Test sign-in waits for Save.** It tests the saved setup and leaves the page for the identity provider, so it
  is disabled while the form has changes that are not saved.
- **Two-step screens carry no instruction sentence.** Set up two-step verification shows the QR code and the
  setup key, then a folded row named Google Authenticator or Microsoft Authenticator holding the steps: the apps
  stay named, as 0094 asked, and the steps are one press away. Two-step verification shows the account's email
  under its title instead of "Enter the 6-digit code from your authenticator app for".
- **An expired email domain confirmation offers Sign in.** An admin sends a new confirmation from Email domains,
  so that is the way forward the expired link gives.

### The design rules

- **No helper copy.** "3 files could not be read" and "Not PDF or Word, skipped: notes.txt" end there; the Rules
  row of a new project has no line under it, since the form marks a missing name, codes or dates itself; HQ's
  Coding rate is marked "optional", with the tier rate as its placeholder.
- **Setup's Save is secondary** in every section, the Practice, Payers and Payments forms and the MIPS measures
  editor included.
- **The queue header and the selection bar share no primary.** Approve all N is the primary until rows are
  ticked. While they are, it turns secondary and the selection bar's Approve N (Confirm N in a project) is the
  primary. The action on the rows the person chose keeps the emphasis; approving the whole lane is the wider act,
  and a purple button beside a selection invites it by mistake. When no ticked row can be approved, the bar offers
  no Approve N and the screen has no primary, which the rule allows.
- **Controls people can see and read.** An off switch's track takes the outline grey (at least 3:1 against the
  surface and panels); a date that cannot be used says why under the field ("Not a date", or the days allowed),
  read with it; Billing's Show visits filter is drawn once, outside the list's loading states, so it keeps focus
  while a view loads.

### Code

- Exports that only tests used are gone or moved into the tests (`currentUser`, `RulesEditor`, `documentTexts`,
  `placeholdersIn`); `useToast` reads the store through `currentToast`. HQ's plan tabs share one `Fact` row and
  `practiceStatus` holds the one `practiceToday`. `StepMark` and the signed addendum draw `CheckMark`. The email
  settings, visit level, share image and pop-up words live in strings files. The recovery codes download as
  `bodha-assure-recovery-codes.txt`.

## Consequences

- The API changes: `GET /api/hq/activity` gains `search` and `limit`, and a bulk audit's `flags` gain `patients`.
  The generated types are refreshed with them.
- No migration and no prompt change.
- The round panel's Approve N notes, primary in DESIGN.md, can still show beside Approve all when the Approve lane
  is filtered to Level correct or Billed lower. This change left that pair as it was.
