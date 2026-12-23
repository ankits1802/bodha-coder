# 0076 PayPal stays: a saved PayPal account charged once a month for the charts read

Date: 2026-11-30

Context: [0074](0074-per-chart-billing.md) moved paid practices to per-chart billing through metered
Stripe prices and removed PayPal, because a PayPal subscription cannot meter usage. The owner asked to
keep PayPal ("we will set up soon"). PayPal's settings were never filled in, so no practice paid through it.

## Choice

- **Vault, then charge in arrears.** At checkout a practice (or an organization with combined billing)
  that chooses PayPal approves saving its PayPal account for later payments: a Vault v3 setup token with
  usage `MERCHANT` and pattern `UNSCHEDULED_POSTPAID`, approved on PayPal, exchanged by Bodha for a payment
  token. Bodha stores only that token (as the subscription id) and the payer's PayPal customer id, never
  card or bank details. Once a month the worker charges the saved account through the Orders API for each
  paying practice's charts of the month before.
- **Bodha keeps the subscription.** PayPal holds no subscription, so the processor contract gains
  `keeps_state`: Stripe's state still comes from its webhooks; PayPal's is written by Bodha through the same
  `apply_subscription` path (access, tier, past due, inbox notice), at confirmation, after each month's
  charges and on PayPal's webhooks. The period ends at the start of each month in the practice's time zone
  (UTC for an organization). A cancel is kept by Bodha and applied after the last month's charge, which
  also removes the saved account.
- **Every chart once.** Charts are recorded as before (0074) with the processor of the subscription that
  paid when they were read; PayPal charts are never sent as Stripe meter events. Each month's charge is one
  append-only `paypal_charges` row per practice with its `paypal_charge_items` (a chart is in at most one
  charge) at each chart's recorded rate; each try is its own `paypal_charge_attempts` row. The request id
  `bodha-<charge>-<n>` rises only after a decline, so a retry after no answer cannot charge twice.
- **Failures.** A decline is tried again after a day; the third makes the subscription past due (the grace
  period and the admins' notice apply), and charging continues daily until it succeeds. A pending capture
  waits for PayPal's webhook. A month without charts charges nothing.
- **Offered only when set up.** PayPal shows next to the card ("Pay with") only when its client id, secret
  and webhook id are set. The settings keep their names (`PAYPAL_CLIENT_ID`, `PAYPAL_WEBHOOK_ID`,
  `PAYPAL_ENVIRONMENT`, the `paypal-client-secret` secret); `PAYPAL_PLAN_*` are no longer read.
- **Terms 1.3** name Stripe and PayPal as the payment processors again (1.2 named Stripe only).

## What the owner does before turning it on

The live PayPal business account must have Vault ("save PayPal for future payments", reference
transactions for the Orders API) enabled by PayPal; then create the REST app and webhook as
[DEPLOY.md](../DEPLOY.md#set-up-paypal) describes and set `AGREEMENT_VERSION` to Terms 1.3.

## Open

- Receipts and invoices: PayPal sends the payer a receipt per charge; Bodha sends no invoice of its own and
  the plan page shows no PayPal charge history yet.
- Charts read after a payer removes Bodha in PayPal are not charged; HQ has no screen for them yet.

Amends [0074](0074-per-chart-billing.md).

Amended 2026-12-23 by [0180](0180-money-and-claims-that-settle-once.md): a charge is stored before PayPal is asked,
and one without a known result is asked again by the same request.
