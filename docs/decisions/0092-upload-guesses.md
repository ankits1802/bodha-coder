# 0092 Upload guesses are kept per field and must be confirmed

Date: 2026-12-06

Context: a review of the upload defaults of [0087](0087-wider-screens-and-quicker-setup.md) found that the
provider's usual place won over the place most files share and set no Check; a value marked Check never held
back Start reading and the bar counted it as ready; editing any field cleared Check for the whole row, and
choosing a provider replaced a place page one had read; the visit type taken from the billed code went stale
when the codes changed; a guess made for one set of files counted as a vote for the next; a second drop while
the first was still being read ended "Reading files" early; the table needed 1,200 px and scrolled sideways on
a 1,366 px laptop; and an upload of files that were all already uploaded opened an empty batch.

## Choice

- **Where a value comes from.** Each row keeps, per field (provider, date, place), whether Bodha guessed it
  (`guessed`) and whether it is still to check (`toCheck`). A value page one read or a person chose is stated;
  only stated values vote. Editing a field makes it stated and clears only that field's Check; Confirm and
  Confirm all make every field of the row stated.
- **Order for a field page one says nothing about**, once page one is read: the value more than half the files
  state and none contradicts (Check), else for the place the provider's usual place (Check only when it differs
  from the place more than half the files state). Earlier guesses keep their value and gain Check when they
  differ from what most files now state. A file not yet read is never filled.
- **Page one says where its values came from.** The preview returns `place_read` (the page labels the place;
  the provider's usual place the matcher falls back on is not a read place) and `to_check` (the fields read
  below the 0.8 confidence, which replaces the row-wide `check`). Only a read place is taken from page one.
- **Choosing a provider** brings its usual place only when the row's place is empty or a guess; a place page one
  read or a person chose stays.
- **Check holds back Start reading.** The bar lists files to check beside those missing a provider, date or
  place and those with a code to fix; the ready count leaves them out; Show focuses the field that holds the
  row back (the missing field, the billed codes, or the first field to check).
- **Visit type.** It follows the billed codes, on page one and on every edit of the codes, until someone picks a
  visit type for the row.
- **Table.** Payor sits under Place and the visit type under the billed codes, each control in a fixed-width
  column, so the table fits beside the sidebar on a 1,366 px screen; on a phone it scrolls inside its own region.
  The counts above the table are announced by a separate polite region a second after they settle.
- **No empty batch.** A planned batch whose files are all already uploaded opens no batch; `batch_id` is null
  when no batch was opened, and the done screen then offers only Upload more.
- **Not done: starting by itself.** Starting the reading without a press, with an Undo toast, was considered and
  left out. Undo would have to hold the upload back on a timer the shared toast does not know about (it has no
  expiry callback), the timer is lost when the person leaves the page while the toast still says the notes are
  being read, and it would send notes for a paid read before the batch visit type or payor could be chosen.

## Follows

- 0087's upload defaults are replaced by the order above; its "Check" no longer lets Start reading through.
- Amended by [0109](0109-same-visit-duplicates.md): a row whose provider, date of service and patient a note already
  holds shows Same visit and is left out until Upload anyway, like a duplicate until Keep; and a batch now opens
  with the first note it keeps, so "no empty batch" also holds when another request stores the same file at once.

- Amended by [0110](0110-visit-level-fixes-of-12-december.md): the visit type is no longer guessed on the upload screen. The server sets it from the first
  billed visit code when no one chose one for the row (any visit family, nursing facility included), records the
  source in the note's history, and follows later billed-code edits unless a person set it. The row's empty choice
  reads Automatic.
