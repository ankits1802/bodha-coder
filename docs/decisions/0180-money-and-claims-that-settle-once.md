# 0180 Money and claims that settle once

Date: 2026-12-23

## Context

A payment, a claim file and a model call each happen outside the database, so what Bodha records must hold when the
answer is late, missing or repeated. A claim must also name each drug line and each place the way the 837P guide asks.
This changes [0051](0051-clearinghouse-837p.md), [0058](0058-figures-open-their-records.md),
[0076](0076-paypal-charged-monthly-from-a-saved-account.md), [0117](0117-engine-fixes-after-review.md) and
[0172](0172-the-visit-facts-a-claim-carries.md).

## Decision

- **PayPal charges.** The charge and its charts are stored before PayPal is asked, and each attempt as soon as it is
  answered. A charge without a known result is asked again with the same `PayPal-Request-Id`, for which
  [PayPal returns the status of the earlier request](https://developer.paypal.com/api/rest/reference/idempotency/). Our
  invoice id belongs to one charge, so `DUPLICATE_INVOICE_ID` means that charge was already paid. A capture webhook also
  settles a charge that has no attempt or no answer. Each subscription is settled apart from the others.
- **An organization without combined practices** reaches its next month, or its end, like any other. Only a payment
  service that sends prices is asked for them.
- **Billing webhooks** of one subscription take turns, and each reads the subscription after the one before it is saved.
- **Drugs** are named by code and modifiers (`J3301`, `J3301-JW`). Details kept by code alone apply whole to a single
  line; several lines of that code share the quantity by their units, to three decimals. A share of zero counts as missing.
- **A service facility needs a nine-digit ZIP code.** X12 states that the ZIP+4 for the billing provider and the service
  location [was intentional](https://x12.org/resources/requests-for-interpretation/rfi-989-zip-code-examples-837p) in
  005010X222. Setup refuses five digits, the claim lists `facility.zip` as missing, and the file check asks for nine.
- **Exports and sending** read on past visits that are held, unready or already sent, until 500 ready ones are found.
- **A claim file found at the clearinghouse** is recorded for every visit in it, whichever visit was chosen.
- **Model spend.** A rule check or a reading of a file to split that was taken back keeps what its answer cost. A price
  that changed between attempts of one read is kept beside the first, under `<model>@<UTC day>`. Model cost this month
  adds up every cost the spend page shows.
- **A chart's rate** is the one in force when its read is stored.

## Consequences

- PayPal keeps a request id for six hours. After that the invoice id guards against a second payment, which needs the
  PayPal account to block a repeated invoice id.
- A facility saved with five digits holds up its claims until an admin adds the other four.
- Model cost this month can be higher than the total of the reads alone.
