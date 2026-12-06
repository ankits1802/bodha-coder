# 0103 Small items of 6 December: the billed-level rail on screen, Bodha-sent follow-ups, sign-in emails, Appearance, older months

Date: 2026-12-06

Context: a sweep of small open items left by earlier records: the visit finding's rail stored but never shown
(0067), the automatic addendum request credited to the coder (0088), a provider whose sign-in email no longer
matches the Providers row (the provider-accounts plan), Appearance missing from Help and the search palette
(the design plan for Appearance and Security), Today's group tiles without a test, months more than a year back
reachable only through the address (0069), the Word original read from the object store on every note detail
(0102), and two records that had gone stale (0094, 0096).

## Choice

- **The rail on the visit-level card.** `detail.rail` (`mdm`, `time` or `code_review`) and `detail.model_code`
  are on the visit finding; `detail.billed_code` is not, it is on CDI gaps and queries. The billed code is already
  on screen: the summary's headline strikes it through beside the supported code. So the card (note review,
  staff only; the provider's level rows are built elsewhere and are unchanged) adds one secondary line when a
  rail is set: "Bodha's reading of the note gave 99310, above what the verified decision making supports" (or
  "the verified total time"), or "...; the billed-code review lowered it". It names Bodha's reading and the
  check, not the final code, because the raise rules can still move the final code after a rail
  (`visit_level._within_raise_rules`). `visitLevel.rail` reads it; an unknown rail or no model code shows
  nothing. `detail.billed_code` on CDI items stays a record field: those rows are about the documentation, and
  the item asked only for the visit card.
- **The follow-up Bodha sends is recorded as Bodha's.** After a provider chooses **Add an addendum**,
  `level_followups.ask_for_addendum` sent the gap questions with `sent_by` copied from the level request, so
  the note's requests, the defense packet ("Sent ... by Cora Lin") and the provider's card ("Requested by Cora
  Lin") named the coder as the one who asked them. Migration 0042 makes `addendum_requests.sent_by` nullable
  and adds `follows_request_id` (a key to the request it follows), with `ck_addendum_requests_one_sender`:
  exactly one of the two is set, so a request is sent either by a person or by Bodha after another request. The
  new column joins the table's write-once trigger, so neither can be rewritten later. The follow-up now has
  no sender and follows the level request. This is how system actions are recorded elsewhere (no person, the
  name "Bodha": `decisions.actor_id` for a provider's keep, 0037; `batches.created_by` for intake, 0006).
  The packet reads "Sent ... by Bodha, after the request from Cora Lin" (`request_askers.sender_label`) and the
  provider sees "Requested by Bodha". Who the request answers to does not change:
  `request_askers.asker_of` (the sender, or for a request Bodha sent the sender of the request it follows) is
  used for the Inbox notices on answer and expiry, the update emails, the reply-to of the provider email, the
  askers it names, and compliance's right to remind or cancel (`compliance_queries.refuse_request_manager`,
  now async). The note view keeps `sent_by` (now nullable) and adds `asked_by`, which the web client's
  compliance check reads. Rejected: keeping `sent_by` as the coder and only relabelling the packet, which leaves
  the record itself saying the coder sent it.
- **"Different sign-in email" on the Providers row.** `GET /api/providers` gains `sign_in_email` for admins
  only: the live account's email when it is not the row's email, compared case-insensitively
  (`provider_accounts.other_sign_in_emails`), else null. A changed row email never changes the account
  (0089), and once the provider signs in the nudges go to the account's email (`signed_in_account`), so the
  Sign-in cell shows "Different sign-in email: ..." as a footnote line. Other staff read the providers list
  too and get null, since account emails are otherwise shown only to admins.
- **Appearance in Help and the search palette.** The palette searches notes and listed no pages, so
  Appearance gets the smallest place in each: Help gains an Appearance section that says where it is, as Help
  already does for the Account page's emails; the palette shows an **Appearance** link (to Account,
  `#appearance`) above the note results when the typed text (three characters or more) starts or contains one
  of its words: appearance, theme, dark, light, text size, font size, reduce motion (`search/searchPages.ts`).
  It is a link, not an option of the result list, so Enter still opens the first note.
- **Older months.** The shared Month menu (Insights' Providers, Compliance's Flagged providers and Copied
  text) lists this month and the 35 before it, three years, the period within which Medicare's recovery
  auditors may review a paid claim; above twelve options the menu has its search box, so a year is a typed
  "2024" away. A month in the address older than the list is now kept and added to the menu
  (`months.chosenMonth`, `monthsWith`); before, it silently fell back to this month, so 0069's address route
  did not work. A later or malformed month still falls back. The address keeps `?month=`, and this month
  leaves it bare.
- **The Word original stays a store lookup.** Notes do not record how they arrived: there is no format column,
  `notes.file_name` is not reliable for it (an EHR pull names every document `<sha256>.pdf` and Word is detected
  by content), and neither the upload batches, the intake messages nor the EHR document rows keep a
  format per note. A column would need a value for every existing note, which only the object store knows. A
  migration that asks the store for each note is ruled out; filling it when a note is opened would write to
  `notes` on a read; a nullable column with a one-off backfill keeps two ways to answer until the backfill
  runs. Against that, the lookup is one `HEAD` in the same region per note detail and save, and a store that
  does not answer already reads as no Word file without failing the request (0102). It stays.
- **Records.** 0094 is amended by 0095 (pricing is settled); 0096 by 0097 (the provider's words route is built).

## Follows

- Amends [0065](0065-appearance.md) (Help and the palette lead to Appearance),
  [0067](0067-billed-level-rails-and-cdi-against-billed-codes.md) (the rail is shown),
  [0069](0069-providers-by-month.md) and [0073](0073-flagged-providers-on-compliance.md) (three years of months,
  and older months from the address), [0088](0088-colour-groups-sampling-and-provider-level-steps.md) (the
  addendum's gap questions are sent by Bodha) and [0089](0089-provider-accounts.md) (the sign-in email on the
  row).
- Migration 0042 comes before 0043, the practices' tier check another change of the same day adds, so the
  release takes the lock on `practices` last ([0095](0095-two-plans.md)); both run in the follow-up release
  with the worker stopped ([DEPLOY](../DEPLOY.md#follow-up-release)). It rewrites no row, so follow-ups Bodha
  sent before it still name the coder (OPERATIONS, Migration 0042, says how to find them).
- Accepted: until the restart of that release ends, a task of the release before answers 500 for a note
  holding a request Bodha sent, since its note view reads `sent_by` as always set. Only a provider choosing
  **Add an addendum** in those minutes creates one, which is unlikely, and the window is minutes.
- Tests: `backend/tests/api/test_level_confirmations.py` (the follow-up has no sender and follows the level
  request; the note view's `sent_by` and `asked_by`; the packet line; on expiry the coder gets the Inbox
  notice and the email), `backend/tests/services/test_request_askers.py`,
  `backend/tests/migrations/test_0042_bodha_sent_requests.py`, `backend/tests/api/test_provider_accounts.py`
  (the sign-in email for admins only, a change of case is not a difference),
  `frontend/src/features/note-review/__tests__/visitLevel.test.tsx` and `permissions.test.ts`,
  `features/setup/__tests__/ProviderSignInCell.test.tsx`, `features/help/__tests__/HelpScreen.test.tsx`,
  `features/search/__tests__/searchPages.test.ts` and `SearchPalettePages.test.tsx`,
  `components/shared/month-picker/__tests__/months.test.ts`, `features/insights/__tests__/providerMonth.test.tsx`
  and the new `features/today/__tests__/GroupCells.test.tsx` (each tile's count, due-soon line and queue link,
  zero counts, and plain text for a viewer and in a billing-only session).
