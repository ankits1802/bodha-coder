# 0160 One subscription for each owner, charts never charged twice, and one definition for each figure

Date: 2026-12-22

## Context

The audit of 22 December found cases where a practice could pay twice, lose access it had paid for, or not be
charged, and figures that two screens counted differently. When a case is in doubt Bodha prefers not to charge
and shows it to HQ.

## Decision

### Subscriptions (amends 0028 and 0074)

- A practice or organization has one live subscription. Another live one is canceled at the processor at once,
  without an invoice or proration, and shown in HQ activity. If the cancel fails, the event is not recorded and
  the processor delivers it again. A stored Stripe subscription is checked with Stripe first, and gives way when
  it has ended there.
- A subscription canceled at once ends access the same day. One canceled at the period end keeps access to it.
- When HQ lets a practice back in from ended or blocked, the live subscription that pays for it sets its plan and
  renewal. A subscription still never lifts a block.

### Charts (amends 0074, 0076 and 0150)

- A failed send is tried again after a rest that doubles from four minutes to four hours, instead of ending after
  ten tries. Stripe refuses a repeated identifier for at least 24 hours, so a chart Stripe may have received is
  given up 20 hours after the first unanswered try. A chart that never left Bodha is tried until it is 34 days
  old. A given-up chart is never charged, and HQ activity shows how many.
- A chart read under one payment service is never sent to another.
- `chart_usages.organization_id` (migration 0074) keeps who paid when the chart was read. PayPal charges follow it
  after a practice joins or leaves combined billing. Null means the practice itself; older rows stay null.
- A practice whose PayPal charge has not settled stays open for the grace days after the period end.

### Figures (amends 0095)

- Insights counts visits by the level group of their first reading in the period, as Today does. A diagnosis
  change is counted apart and does not lower the share that matched.
- Billing's Held for provider counts the approved visits its list marks as held.
- A queue estimate is left out when a changed code has no fee.
- HQ counts active providers. A trial's charts read as free in the trial.

### Words

- The landing page, Terms, Privacy Policy and Security Overview say who sends claims, that administrators can
  still sign in to billing, what a Google Drive connection grants, and that an approval by Bodha carries no
  person's signature.

## Consequences

- Migration 0074 only adds a nullable column with its key and index, so it runs beside the earlier code.
- Two open checkouts can still both be paid; the second is canceled when Stripe reports it.

Amended 2026-12-23 by [0173](0173-files-that-hold-several-notes.md): a file that is split again is charged only for notes beyond the most it had in one split, and the month's figures leave the uncharged notes out.
