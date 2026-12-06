# 0071 Service tiers per practice, set by Bodha HQ and priced per chart

Date: 2026-11-30

Context: in the 28 November review Dr A K (clinical lead) asked that what a practice gets be decided at
the admin end, per chart: about 20 cents for the core checks, 50 cents once the providers are looped in
with questions and addenda, 75 cents with MIPS and HCC, against 90 cents to a dollar for manual coding. A
practice on the top tier can switch everything on and off; the key stays with Bodha. Until now every
practice could switch every check itself, and plans were priced only per provider.

## Choice

- **Three tiers in `services.service_tiers`.** `coding` (20¢) includes the visit level, diagnoses and
  audit risk checks (`em`, `icd`, `audit`); `queries` (50¢) adds the CDI check (`cdi`), which produces the
  questions for providers, and the right to send them (with the addendum loop); `complete` (75¢) adds
  quality measures and risk adjustment (`mips`, `hcc`). Audit risk stays in the first tier because it
  decides what goes to compliance; the diagnosis findings that ask the provider stay visible in
  `coding`, but sending them is refused. `TIER_CHECKS` is the only home of the mapping; the API sends
  each practice's entitled checks and, for every check, the lowest tier that includes it, so the screens
  never repeat it.
- **Stored on the practice.** `practices.service_tier` and `practices.chart_rate_cents` (null means the
  tier rate; HQ may set 0 to 10000 cents). Migration 0029 adds them with `complete` for every existing
  practice, so nothing a practice uses today is switched off, and `NEW_PRACTICE_TIER` keeps new practices
  and trials on `complete` too, so a trial shows the whole product until Bodha sets the tier it signs for.
- **Only HQ changes it.** `PUT /api/hq/practices/{id}/service-tier`, recorded in `activity` as `service
  tier changed` with the before and after of the tier, the rate and every check it switched off. A lower
  tier switches off the stored checks it leaves out, so what a practice sees in Setup is what runs.
- **Fails closed everywhere.** `PUT /api/practice/checks` answers 403 for a check outside the tier; the
  analysis asks the model only for the sections of checks the tier includes, whatever is stored; an
  unknown tier entitles nothing. `refuse_provider_query` refuses questions for providers below
  `queries`, and the session's `can_ask_providers` lets the screens hide Ask for addendum.
- **Seen by HQ and by the practice.** The HQ practice page (Plan & renewal, with Change tier) and the
  practice's Plan page show the tier, the rate (with the tier rate when HQ set its own), the charts read
  this month in the practice's time zone and charts times the rate. A chart counts once, in the month its
  first successful read finished; reading it again after an addendum, a new visit type or a payer does
  not count it twice, and a note voided after it was read still counts.
- **Card billing does not change.** Subscriptions stay per provider through Stripe and PayPal. Charging
  per chart needs the owner to set up metered prices (a Stripe meter or usage records, PayPal has no
  equivalent) and their secrets; until then the amount is shown, not charged.

Amended by [0087](0087-wider-screens-and-quicker-setup.md): the queries tier is shown as Coding and feedback, and its check as Feedback for providers; price and checks are unchanged.

Amended by [0095](0095-two-plans.md): two plans, Complete (every feature, now 50 cents) and Enterprise (Complete at a rate HQ arranges); Coding and feedback is retired and its practices moved to Complete, Coding is kept only by practices already on it, and no tier can be lowered, so no check is switched off.
