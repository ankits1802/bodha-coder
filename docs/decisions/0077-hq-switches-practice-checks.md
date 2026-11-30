# 0077 Bodha HQ switches each practice's checks

Date: 2026-11-30

Context: Dr A K asked that what a practice gets be decided "from the admin end", and the owner asked that the
features be switchable per practice and from HQ for every practice. Decision 0071 let HQ set a practice's tier and
let the practice's admin switch checks within it, but HQ could not switch a practice's checks itself.

## Choice

- HQ's practice page (Plan & renewal) shows the practice's checks with the same editor the practice's Setup uses
  (`components/shared/practice-checks/ChecksEditor`), and saves them with `PUT /api/hq/practices/{id}/checks`.
- One rule set for both: `practice_setup.checked_checks` (every check named, risk adjustment needs diagnoses,
  nothing outside the tier). HQ changes the tier first when a practice needs a check its tier leaves out.
- Each HQ change is recorded as `practice checks changed` with each check switched as a before/after change; a
  closed practice cannot be changed.
- The practice's admin keeps switching checks within the tier in Setup; whoever saves last wins, and both kinds of
  change are in the records.

The features that follow a check follow it on both screens: Bodha's CDI questions and the refined assessment and
plan with CDI, quality measures with MIPS, risk adjustment with HCC. Sending any question to a provider, Bodha's or
one the coder writes, also needs a tier that includes questions for providers (0071).
