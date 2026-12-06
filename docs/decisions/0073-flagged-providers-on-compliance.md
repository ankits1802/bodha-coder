# 0073 Flagged providers on the Compliance page

Date: 2026-11-30

Context: in the 28 November review Dr A K asked for the director of compliance to see "the providers who
are in red" and how many of their notes were poor, so the director can call the provider and take action:
"he sees only the flagged providers and flagged notes". The Compliance page listed only the notes waiting
for compliance, and a flagged note leaves that list once compliance confirms, keeps or asks the provider
for an addendum. Insights already had a month report per provider (0069) with a Flagged count.

## Choice

- **One month report, two readers.** The Compliance page reads `GET /api/insights/providers` (its roles,
  admin and compliance, are insight readers) and keeps the providers with at least one flagged note, most
  flagged first, then most visits, then by name. No second aggregation: a flagged visit is the 0069 rule
  (not voided, date of service in the month, `flagged_by` set), so "flagged" means a person flagged the
  note at some point, even if compliance has acted on it since.
- **High risk joins the report.** `provider_month` counts a visit as high risk when its current analysis
  has a Critical audit risk (`services.finding.SEVERE_AUDIT`), the rule that sends a note to compliance by
  itself. Insights shows it as a High risk column; the Compliance row shows it with visits and billed too
  high.
- **The notes behind a provider.** `GET /api/compliance/providers/{provider_id}/flagged?month=` (admin and
  compliance only) lists the provider's flagged visits in the month with the reason as recorded: the
  latest flag row in `note_changes`, because compliance clears `flag_reason` when it acts. It writes
  `listed flagged notes` with the row count and month to the access log, as the compliance list does. A
  provider of another practice answers 404.
- **The month menu is shared.** `recentMonths`, `chosenMonth`, `monthLabel` and the Month menu moved from
  Insights to `components/shared/month-picker`, used by both screens; the month lives in `?month=`.
- **Red with a word.** Each provider row carries a red dot with "3 flagged", so the colour is never the
  only signal.

Builds on [0069](0069-providers-by-month.md).

Amended by [0103](0103-small-items-of-6-december.md): the shared Month menu lists three years and keeps an older month from the address.
