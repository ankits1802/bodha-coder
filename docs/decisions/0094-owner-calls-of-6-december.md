# 0094 The open product calls of 6 December, and evidence on the right

Date: 2026-12-06

Context: the owner asked Bodha to settle the calls still open after the 5 December meeting and its follow-up
(0087 to 0091) on its own recommendation, to make the supporting evidence of a note follow on the right
side of note review, and to close the review findings of the day.

## Choice

- **Evidence on the right.** Every finding row in Coding review, except the visit level whose card already
  lists its quotes per element, shows **Evidence in the note**: the finding's quotes as text buttons tinted
  with the highlight colour the same sentence has in the note (`findings.markTone`, shared with
  `marksFor`). A quote marks the sentence in the note and scrolls to it; a highlight in the note opens its
  finding (0087). The **N supported** list opens by default, so the evidence behind the codes that stand is
  on screen without a click.
- **Billed higher stays coder first** (P1). The meeting set it that way; the product team's chart asks the
  provider first. Asking on placement instead of on approval would send questions about notes no coder
  has looked at.
- **Copied text and repeat visits follow the audit switch** (P2). They are audit findings; a practice that
  turns audit off under Features does not get them, like every other audit risk. Only hospital inpatient
  visits (21) skip the weekly window by default; nursing facility visits are always checked, since frequent
  visits there are what the meeting asked to flag.
- **Remember this device starts unticked** (P3). A provider's link is often opened on a shared clinic
  computer; remembering it is a choice the provider makes on their own device.
- **Release notes go to active HQ members only** (P4). An invited member has their invitation; notes start
  with the next release after they join.
- **Lane headings stay** (meeting item 13). The meeting's "level correct" heading is the green group, shown
  on Today and as the queue's visit-level filter; naming the Ready to approve lane "Level correct" too would
  give one name two meanings, since a level-correct note with a diagnosis change waits in the coder lane.
- **Two-step setup names the apps**: "Open Google Authenticator or Microsoft Authenticator, tap + and
  choose Scan a QR code" (meeting item 29). The hand-off token now carries the account's token version and
  enrolment raises it, so the token stops working once two-step is on, and an admin's reset ends it too.
- **Provider sign-in**: a provider whose sign-in is more than 12 hours old is signed out when they try to
  sign and returned to the same page after signing in (`client.signInReturningHere`); the nudge's practice
  survives an expired session the same way. Admins can **Reset two-step** for a provider. An answered
  level request stays on the provider's note page for 12 hours, and answering again is refused.
- **Providers removed or made inactive** lose their intake folders, and a second Remove records nothing
  new; an upload locks its provider row so a removal cannot slip between the check and the batch.
- **Full width** reaches the last two capped pages (new practice, record verification), and HQ's account
  menu offers **Appearance** (its security page).

## Follows

- Amends 0087 (supported list open; evidence on both sides), 0082 (remember this device), 0088 (P1 and
  lane headings), 0089 (sign in again, reset two-step, answered levels) and 0091 (the audit switch).
- Still with the owner: pricing (base price and which plan carries provider questions), analytics on
  medical necessity and chief complaints, sending ChartMate notes to Assure for a full audit, the ChartMate
  notification and CDI tab for providers, and Roof intake (waiting on Infinite's API details).

Amended by [0095](0095-two-plans.md): pricing is no longer with the owner. The owner set two plans, Complete at
50 cents per chart with every feature (provider questions included) and Enterprise at a rate arranged with Bodha.

Amended by [0104](0104-note-review-in-four-tabs.md): the evidence stays on the right: the visit's quotes lead the Overview and every other finding keeps its Evidence in the note.
