# 0066 Ask for addendum replaces Return to coder, and questions come first in the review

Date: 2026-11-30

Context: in the 28 November review with Dr A K (clinical lead), the note with a high audit risk opened in
the compliance lane with Keep, Return to coder and Confirm. He read "Return to coder" as the way to send the
note back to the provider and asked for the wording "Return to provider" or "Ask for addendum" instead: the
coder's three choices are approve, ask the provider for an addendum, or flag for compliance, and the
director of compliance acts on the provider, not the coder. He also asked for the CDI questions to come
first so they can be marked and sent without scrolling, for the right-hand side to be shorter, for HCC to
stay out of the way, and the nine-question ask dialog could not be sent: the Send button sat below the
dialog's clipped edge and the dialog did not scroll.

## Choice

- **Ask for addendum from compliance.** In the compliance lane an admin or compliance person, never the
  person who flagged the note, may send the provider questions with `POST /api/notes/{id}/ask` (the route
  now takes `QUERY_SENDERS`: admin, coder, cdi, compliance). `services.compliance_queries` refuses anyone
  else while the note waits for compliance (409 "this note is waiting for compliance", 403 for the flagger),
  keeps the old rule outside that lane (only admin, coder and cdi ask), and on sending clears the flag with a
  `note_changes` row "Asked the provider for an addendum", sets `compliance_cleared_by` and writes
  `compliance ask` to the access log. Placement then puts the note in the provider lane, waiting on the
  provider; after the signed addendum Bodha reads it again and places it as usual, and because compliance
  cleared it a high audit risk does not send it back to compliance by itself.
- **The buttons.** Compliance's claim bar is Keep the billed level, Ask for addendum and Confirm; on the
  Compliance list Ask for addendum is a link that opens the note with the ask dialog (`?ask=1`, cleared
  when the dialog closes). The coder's bar keeps Flag for compliance, Approve and the ask button, renamed
  Ask for addendum. Sending from compliance shows "Sent to the provider" and goes back to Compliance. The
  open-question helpers moved to `components/shared/noteQuestions.ts` because both screens count them.
- **Return to coder leaves the screens.** No screen offers it any more; the return dialog and its client
  call are removed. The API keeps `decision: "return"`, its tests, the stored returns, the returned lane
  reason and the decide-again rule, so notes returned before today keep working. If Dr A K confirms
  compliance never sends a note back to a coder, remove the decision and its tests in one change.
- **Questions first, shorter overview.** The list order is Before you approve, Questions, Changes, Audit
  risk, Risk adjustment, Audit and wording. Audit risks are their own group and filter (they had shared
  Risk with HCC); HCC rows and the score panel show under HCC only when the practice checks HCC, which
  stays off by default. The filter row shows Overview (was All) and only the filters that have something;
  `filter=risk` and `tab=risk` open Audit risk. In the Overview the audit checklist and quality measures
  fold behind an Audit checklist text button; the Guidance filter shows them open.
- **Dialogs scroll inside.** `Dialog` keeps its title and footer fixed and scrolls the body within the
  small viewport height, so a long ask dialog always shows Send. The provider dialog dropped its own
  scrolling for it. The ask journey checks Send is in view on a 390 by 520 screen.
- **Demo answers.** The demo model now adds a CDI question to its audit-risk note, so the seeded
  compliance note can be asked about; its lane is unchanged.

Amends [0043](0043-one-findings-list-and-returns.md) (order, filters, returns from the screens).

Amended by [0102](0102-engineering-leftovers-of-6-december.md): the API no longer accepts `decision: "return"`; returns stored before keep working.

Amended by [0104](0104-note-review-in-four-tabs.md): questions have their own tab, each with an Ask / Skip toggle; Ask for addendum counts the questions ticked; the suggested assessment and plan is a row of the Overview's Details.

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

Approve (or Confirm) is the primary button even while Bodha's questions are open; Ask for addendum is secondary
and counts what To fix includes.

## Amended 2026-12-22 by [0161](0161-choices-approvals-and-clearances-follow-the-reading.md)

Compliance's clearance covers the reading it was given on and the one after the signed addendum. It ends with a
replaced document, a new reason, or a request that expires or is cancelled.
