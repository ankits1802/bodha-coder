# 0069 Providers by month on Insights

Date: 2026-11-30

Context: in the review call of 2026-11-28 Dr A K asked for a month-end view per provider: at the end of a
month, how many visits each provider had, how many were coded right, billed too high or too low, how many
went back to the provider and how many went straight to billing. Insights' provider table showed only notes
read in the rolling period and a matched share, and Insights has no calendar month.

## Choice

- **A calendar month by date of service.** The report counts visits whose date of service falls in the
  month (`month_bounds` in `core/calendar.py`), the unit the practice bills and batches by, not when the
  note was uploaded or read. Voided notes are left out. The rolling periods (7, 14, 30, 90 days) stay for
  the rest of Insights; a month does not fit a number of days.
- **Its own panel and endpoint.** `GET /api/insights/providers?month=YYYY-MM` (insight readers; the
  practice's current month when left out, 422 for anything that is not a month) returns one row per
  provider with a visit in the month, most visits first, then by name. The Providers panel on Insights,
  Overview has a Month menu (this month and the eleven before it, in the address as `month`) and stays
  on the page when the period above it is empty. The old `providers` rows of `GET /api/insights` (notes
  read in the period and the matched count) are removed with their table.
- **What each figure counts** (`services/provider_month.py`):

  | Figure | Visits counted |
  |---|---|
  | Notes | every visit not voided |
  | Matched, Billed too high, Billed too low | Bodha's current E/M finding is keep, lower or raise; the same reading as Billed codes vs. the note, so a visit not read yet is in none of them |
  | Sent to provider | at least one request of questions that was sent, answered or expired (`ASKED_STATUSES`, as Provider queries counts them); a cancelled request does not count, nor a level-change confirmation |
  | Flagged | flagged for compliance by a person at any time (`notes.flagged_by`), even if compliance later cleared it; a note routed to compliance only for its audit risk is not flagged |
  | Straight to billing | approved or exported, the approved claim equal to the billed codes (`claim_changes` is 0), never sent to the provider and never flagged |

  A visit Bodha found billed too high whose coder kept the billed level and approved it unchanged counts
  in both Billed too high and Straight to billing: the first says what the note supports, the second what
  happened to the claim.
- **Plain figures.** Per [0058](0058-figures-open-their-records.md) a figure links only when a list
  shows exactly its records. The queue lists open work, not a month of visits by date of service, so these
  figures stay text.

## What follows

The table has eight columns and scrolls sideways inside its panel at phone width. A practice of 100
providers lists every provider; the old table stopped at 20. Choosing a month further back than a year
needs the address (`?month=`), which the server accepts for any month.

Amended by [0103](0103-small-items-of-6-december.md): the Month menu lists three years (this month and the 35 before it), and a month in the address older than that is kept and shown in the menu instead of falling back to this month.
