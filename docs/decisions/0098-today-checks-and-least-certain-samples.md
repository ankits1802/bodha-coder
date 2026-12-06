# 0098 Today's checks, the same figures in the morning email, and samples where Bodha is least sure

Date: 2026-12-06

Context: plan 6c asked Today for figures beyond the waiting counts: for admins, the share of notes level
correct this week, samples waiting to be checked, and notes waiting on providers more than 2 days, with the same
counts in the morning email ([0084](0084-morning-email-names-what-needs-help.md)). The email already had
"Provider questions with no answer after 48 hours", counted from when the request was scheduled to go, while the
queue's Asked: More than 2 days filter ([0093](0093-provider-answers-round-agreement-and-remind-all.md)) counted
from the first email actually sent: two definitions of the same wait. Separately, the product team's chart (item
G3) asked that a sampled round ([0088](0088-colour-groups-sampling-and-provider-level-steps.md)) also check the
notes where Bodha's own reading is least certain. Bodha stores no confidence number; the visit-level finding
records how its level was reached ([0078](0078-evidence-locked-visit-levels.md)).

## Choice

- **Today's Checks** (`GET /api/today/figures`, `services.today_figures`), a row of tiles under By visit level:
  - **Level correct this week** (admins): of the notes, not voided, whose first reading (analysis revision 1)
    finished this week, the ones with a visit-level group, and how many of them are level correct; shown as a
    share with the count behind it ("82%", "41 of 50 visit levels"), or "No visit levels read yet". The week runs
    Monday 00:00 to Monday 00:00 in the practice's time zone (`calendar.week_bounds`). A note with no confirmed
    visit level is left out: its level is unknown, not wrong. A rate stays text (DESIGN, Figures).
  - **Level correct samples to check** and **Billed lower samples to check** (admins, coders and compliance, the
    people who check samples): sampled notes of open rounds with no result (`round_members.samples_to_check`),
    each opening the queue filtered to its group, where the round panel holds them. A group appears when its
    sampling is on or it still has samples waiting.
  - **Waiting on provider more than 2 days** (admins): the count of the queue's Waiting on provider view with
    Asked: More than 2 days (`worklists.LONG_WAIT_VIEW`, `long_wait_count`), opening that view, where Remind all
    is.
  CDI, billers and viewers get no Checks; the route refuses them, and the server sends only what the role may
  see. The tiles load on their own: nothing shows while they load or when there is nothing to show, and a
  failure shows its message with Try again.
- **One definition of a long wait.** `worklists.asked_and_open(moment, now)`: a request still sent, its link
  live, whose first email went at or before `moment`. The queue filter, Today, the morning email and the
  escalation all use it with 48 hours.
- **The morning email** keeps its rules: help items only on days their count is above zero, the summary only for
  people who keep it on. For admins, "Provider questions with no answer after 48 hours" becomes **Notes waiting on
  providers more than 2 days**, linking to the Asked: More than 2 days view; sending it still marks the requests
  behind it escalated. **Level correct samples to check** and **Billed lower samples to check** join the help
  items, each linking to its group. Admins' summary adds **Level correct in the last 7 days: 82% (41 of 50)** (the last 7 days rather than the calendar week, amended after review: at 07:00 on a Monday the week holds nothing yet) when a visit
  level was read this week (a tenth of a percent at most, as on Today). Counts and links only, never a patient.
- **Least-certain picks.** After the random stratified sample and the risk picks, a round adds the notes where
  Bodha's reading is least certain (`services.level_doubt`). Each note's doubt is the number of these signs in the
  visit-level finding of the reading it joins the round with:
  - **answers differ**: the level is not what every answer gave: a rail is set (the verified evidence, the time or
    the billed-code review set a level below the model's code), or the verified evidence reaches a level other
    than the model's code (`codes.em.highest_supported`);
  - **quotes dropped**: at least one quote the model gave was not found in the note (`detail.unverified`);
  - **fewest elements**: the level Bodha found rests on exactly two of the three decision-making elements at its
    level, the fewest the AMA table allows, and the counted total time does not reach it on its own.
  Notes with doubt above zero and not already sampled are ranked by doubt, ties settled by the round's stored
  seed, and the first are taken up to the cap: **a fifth of the random sample, rounded up, and never more than
  5** (1 for a sample of 5, 2 for 10, 5 from 25). So a round's sample is at most the random sample plus one note
  per top visit level, one per new provider and this cap. Picks happen after the earlier draws, so the same seed
  still draws the same random sample.
- `services.finding.VISIT_KIND` is the one home of the visit-level finding's kind; five modules kept their own.

## Follows

- Amends [0084](0084-morning-email-names-what-needs-help.md) (the provider item and its clock, the sample items,
  the share line), [0088](0088-colour-groups-sampling-and-provider-level-steps.md) (least-certain picks, Today's
  sample tiles) and [0093](0093-provider-answers-round-agreement-and-remind-all.md) (the long-wait definition is
  shared).
- A request written two days ago whose first email went yesterday no longer escalates: the wait counts from the
  email.
- No migration: every figure is read from existing tables.
- "Fewest elements" fires on many ordinary visits, since two of three is common; it ranks below a reading with
  two signs, and the cap keeps it to a few notes a round. Its weight is worth revisiting once rounds have checked
  enough least-certain picks to compare their miss rate with the random sample's.
- A browser journey (`review-rounds.spec.ts`, seed `rounds-day`) draws a round from the queue's round panel,
  marks the samples right and approves the rest; its practice sits in a time zone away from the 07:00 daily
  draw and has the audit check off, so ten similar synthetic notes are not read as copied text.
