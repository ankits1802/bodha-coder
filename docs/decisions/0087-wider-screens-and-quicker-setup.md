# 0087 Wider screens, quicker setup and upload, and highlights that lead to their finding

Date: 2026-12-05

Context: the 5 December walkthrough with the practice's clinical leads, and the owner's review of it,
asked for a set of smaller changes before the larger review workflow and the provider login (recorded
separately once decided):

- The app sat in a 1,160 px column (note review 1,380 px), leaving empty space to the right on wide
  screens. The owner wants every screen to use the whole width.
- A provider could not be deleted. A trial allows two active providers, so one added by mistake blocked
  the right one, and the Active switch was hidden under More.
- The team spells it "payor", "Checks" read as something else, and "Questions for providers" undersold
  what the practice gets.
- Appearance (dark mode) was hard to find.
- Uploading many notes meant choosing the same provider, date and place again, and Start reading gave no
  reason when it stayed off.
- Highlights in the note led nowhere; some had no entry on the right at all. The meeting wanted the
  billed code and Bodha's code side by side, and fixed the colours: green level correct, red billed
  higher, orange billed lower. The suggested assessment and plan was taken for the provider's own text.

## Choice

- **Full width.** The shell and note review lose their width caps (`--container-content`,
  `--container-review`), and so do the panels on Account, Help, Single sign-on and the HQ places panel.
  Dialogs, drawers, sign-in and the provider page keep theirs.
- **Removing a provider.** `DELETE /api/providers/{id}` (admins). `providers` is a retained table that
  refuses DELETE (0038), and that guard stays. So a provider nothing points at is removed, not deleted:
  made inactive, stamped `removed_at` (migration 0034, never active again), its intake folders dropped,
  and left out of the providers list for good. Any other provider is made inactive, keeping its notes,
  claims, requests and signatures. What "points at" means comes from the foreign keys in the model
  metadata, so a new table is covered without a list to maintain. Activity: `provider removed` or
  `provider made inactive`. The Active
  switch moves out of More, each row gets Remove, and the count counts active providers.
- **Words.** "Payor" in everything a person reads: screens, the guide and the messages the API returns
  (`choose an active payor`, `payor not found`, ...). Field names, routes, stored data, activity names,
  claim files, appeal letters and the remittance word "Downcoded" (what a payor did) keep "payer".
  "Checks" becomes "Features" (Choose the features, Save features, Every feature included), "Questions
  for providers" becomes "Feedback for providers" and the tier "Coding and questions" becomes "Coding and
  feedback". Prices and tiers are unchanged; the pricing proposals from the meeting wait for the owner.
- **Appearance** is an item of its own in the account menu, opening Account at the Appearance panel,
  which now comes first.
- **Upload defaults.** A practice with one provider gives every file that provider, its usual place and
  payor before page one is read. After page one, a file still missing a provider, date or place takes the
  value all the other files share and shows Check; else the provider's usual place. The visit type
  follows the billed E/M code (AMA CPT: new patient 99202 to 99205, 99341 to 99345, 99381 to 99387;
  established 99211 to 99215, 99347 to 99350, 99391 to 99397) and never replaces a choice. Confirm all
  clears Check on every placed row. The bar says what blocks Start reading and Show goes to it; one batch
  ends on Open in the review queue. The drop area is redrawn (a softer 1.5px outline, a title and the
  formats).
- **Highlights.** Each mark carries the keys of its findings (`lib/highlight` `Mark.keys`); overlapping
  quotes merge their keys instead of dropping one. Note review highlights only findings the list shows
  under the chosen filter (`reviewList.shownEntries`), so every highlight has its entry. A highlight is a
  keyboard-reachable button that opens a card beside the words with the finding and Show in findings,
  which opens the folded supported group when needed and focuses the entry.
- **Two-step setup.** Each time the setup step opened, Bodha made a new secret, so a code already
  scanned stopped working, and the 5-minute hand-off ran out mid-setup ("Sign in again"). The setup
  secret is now derived from the sign-in hand-off (HMAC of the server key over it, 20 bytes as base32),
  so it stays the same however often the step is reopened within one sign-in, and a new sign-in still
  gets a new one; a secret is never carried across sign-ins, so a password alone cannot plant one. The
  hand-off lasts 15 minutes during setup (5 for the code itself), and each sign-in attempt carries its
  own random `attempt` value so two in the same second still differ.
- **Visit level.** Verdicts read Level correct (green), Billed higher (red), Billed lower (orange) and
  Could not confirm (grey); "Upcoded" and "Downcoded" leave the screen until the practice's counsel
  advises on wording. The summary strikes through the billed code beside the supported one. The refined
  assessment and plan is now the Suggested assessment and plan, "Written by Bodha, not in the note", in a
  dashed box.

## Follows

- The reason picker (overrides and returns) takes focus before it is painted and scrolls itself clear of
  the sticky claim bar, so a reason key pressed at once lands and the focused reason is never hidden.

- 0079's verdict words and colours change as above; 0071's tier name changes, not its price or checks.
- [0092](0092-upload-guesses.md) keeps the upload guesses per field: the place most files share comes before
  the provider's usual place, only values page one read or a person chose vote, Check holds back Start reading,
  and the visit type follows every edit of the billed codes until someone chooses one.
- 0065: Appearance is also reached from the account menu.
- Not in this record: sampling of level-correct and billed-lower notes, the provider's two choices for
  billed-higher notes, provider accounts, the original PDF beside the findings, Roof intake and the
  repeat-visit windows. They need the owner's answers first.

Amended by [0095](0095-two-plans.md): the Coding and feedback tier is retired; feedback for providers comes with Complete.

Amended by [0104](0104-note-review-in-four-tabs.md): note review still fills the window, and the note and the findings now scroll on their own beside each other; the summary card above them is gone.

Amended by [0110](0110-visit-level-fixes-of-12-december.md): the visit type follows the billed codes on the server, not on the upload screen.
