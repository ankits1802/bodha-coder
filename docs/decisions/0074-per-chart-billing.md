# 0074 Practices pay per chart read, at the rate of their tier, through Stripe

Date: 2026-11-30

Context: decision 0071 gave each practice a service tier priced per chart (Coding 20 cents, Coding and
questions 50 cents, Complete 75 cents, or a rate HQ arranges) but left card billing per active provider
(Essentials $149 and Professional $249 a month). The owner decided that per-chart billing replaces
per-provider billing for every paid practice, so nobody pays both ways, and that the plan chooser picks a
tier instead of a plan. No Bodha subscription existed in Stripe on that day.

## Choice

- **One paid plan.** The catalog is Trial (free, 5 users, 2 providers), Per chart (no user or provider
  limit: paying per chart already scales with use) and Enterprise (arranged with Bodha). Migration 0030
  renames the stored plans `essentials` and `professional` to `per_chart` in practices, organizations and
  subscriptions, sets every subscription's interval to monthly and drops `subscriptions.quantity`.
- **Metered Stripe prices, found by lookup key.** Each tier has a Stripe product, a monthly usage-based
  price and a Billing Meter of its own (`bodha_chart_coding`, `bodha_chart_queries`,
  `bodha_chart_complete`, created in the live account on 2026-11-30). The adapter finds a price by its
  lookup key and keeps the id for the life of the process, so no price id is a setting and no
  infrastructure change was needed. A rate HQ arranges gets its own meter and price under the tier's
  product (`bodha_chart_<tier>_<cents>c`), created on first use: two prices on one meter would each bill
  the customer's whole usage, so a meter is never shared.
- **Checkout.** A practice admin picks a tier and pays by card; the subscription holds that tier's price
  and the tier travels in the subscription metadata, applied when the subscription first goes live. An
  organization's checkout carries one price for each tier and rate among its combined practices. A
  practice whose rate HQ arranged can subscribe only on that tier.
- **Changing tier.** A practice paying itself changes tier on the Plan page: the new price is added to
  the subscription first, then the tier applies. Items are never removed during a period, so charts
  already reported are billed at the rate they were read at; a price no longer used bills nothing.
- **Usage.** When a note's first successful read is stored and the practice, or its organization, has a
  live subscription, one append-only `chart_usages` row keeps the tier, rate and read time; a read again
  never adds one, a trial never does. Every five minutes the worker sends unsent charts as meter events
  (identifier `chart-<note id>`, so Stripe drops a repeat; timestamp the read time) after making sure the
  subscription carries the chart's price, and writes each attempt as its own `chart_usage_sends` row:
  sent, failed (retried, given up after 10) or skipped (the subscription ended before the chart was
  sent). Both tables are in the practice purge.
- **PayPal is removed.** PayPal subscriptions cannot bill usage, no PayPal subscription existed and its
  credentials were never set, so the adapter, its settings and its tests are gone. The stored vocabulary
  keeps `paypal` so the constraint and old rows stay valid.
- **Words.** The pricing page, teaser, structured data, Plan page, HQ spend (now the rate per chart
  beside the model cost per note) and the Terms' pricing, payment, renewal, cancellation and seats
  clauses say per chart, charged monthly in arrears; the Terms' effective date is 30 November 2026.

## What remains

- `AGREEMENT_VERSION` in `infra/tofu/modules/app/tasks.tf` labels the Terms new sign-ups accept; it
  needs a bump and a `tofu apply` for the changed Terms.
- `infra/tofu` still sets `STRIPE_PRICE_*` from `var.billing.stripe_prices` and still holds the PayPal
  variables and secret; the app ignores them. Removing them needs a `tofu apply`, and `stripe_on` in
  `tasks.tf` must then depend on something other than that map, or the Stripe key stops being injected.
- The Essentials and Professional prices stay active in Stripe until this release is live; archive them
  then.

Amends [0028](0028-subscription-billing.md) (per-provider plans and PayPal),
[0044](0044-organizations-and-domain-join.md) (combined billing quantity) and
[0071](0071-service-tiers.md) (card billing per provider).

Amended by [0095](0095-two-plans.md): Complete's listed price is 50 cents, a new price on Complete's meter that took the lookup key `bodha_chart_complete`; the adapter keeps a price per chart price, refuses one that bills another rate and never adds a second item for a meter.

Amended by [0102](0102-engineering-leftovers-of-6-december.md): `infra/tofu` no longer sets `STRIPE_PRICE_*` or the PayPal plan ids; `billing.stripe` decides whether the tasks get the Stripe secrets.

Amended by [0150](0150-leaving-combined-billing-and-engine-guards.md): a practice that left combined billing has its charts recorded and sent to the organization's live subscription until `organization_pays_until`, judged on the practice's day of the read.

Amended by [0154](0154-outside-connections-mail-and-trials.md) (2026-12-22): a practice on trial reads and adds at most 10,000 files in 24 hours.
