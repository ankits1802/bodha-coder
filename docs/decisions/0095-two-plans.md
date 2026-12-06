# 0095 Two plans: Complete at 50 cents per chart, and Enterprise at a rate arranged with Bodha

Date: 2026-12-06

Context: [0071](0071-service-tiers.md) priced three service tiers per chart (Coding 20 cents, Coding and
feedback 50 cents, Complete 75 cents) and [0074](0074-per-chart-billing.md) billed them through one Stripe
price and usage meter per tier, with a price and meter of its own for each rate HQ arranges. In the 5 December
meeting the owners agreed to start at 50 cents per chart and let customers negotiate down with Bodha, to keep
two plans, to put feedback for providers in the base plan, and to make Enterprise a wholesale rate for large
groups set by discussion and never shown. The owner then decided: **Complete** at 50 cents with every feature,
and **Enterprise** with the same features at the rate HQ arranges, shown publicly without a price; nobody's
price goes up; Coding practices keep 20 cents and their features until they move; arranged rates stay.

## Choice

- **Enterprise is Complete with a rate HQ arranged, not a tier of its own.** It has the same features, so a
  new tier value would copy Complete's checks, need a new product, meter and listed price in Stripe for a
  tier that has no listed price, and a new value in every vocabulary. The arranged rate already exists
  (`practices.chart_rate_cents`, a price and meter per rate created on first use, `bodha_chart_complete_<cents>c`),
  so Enterprise costs no Stripe setup. `service_tiers.is_enterprise` is the one test (Complete and an
  arranged rate); the API sends it as `enterprise` in the service view, and every screen names that plan
  Enterprise from it. The plan catalog's Enterprise entry (pricing `custom`) stays the public card.
- **Tiers.** `models/service_tiers.py` keeps `SERVICE_TIERS` (`coding`, `queries`, `complete`) as the
  vocabulary of stored chart reads, adds `RETIRED_TIERS` (`queries`) and `PRACTICE_TIERS` (`coding`,
  `complete`, the only tiers a practice can be put on, enforced by the API's request bodies and
  `set_service_tier`; the database check still allows `queries`, see the migration below), and
  becomes the home of `TIER_RATES_CENTS` (Coding 20, Complete 50) so the Stripe tool can read it without the
  app's settings. `service_tiers.OFFERED_TIERS` is Complete alone. Feedback for providers comes with
  Complete; Coding stays without it.
- **Who can be on what.** Checkout, a practice's own change of tier, a subscription's tier and HQ all go
  through `refuse_unoffered_tier`: a practice may take an offered tier or keep the one it is on, so Coding is
  kept, never given. HQ's Change tier offers Complete, Enterprise (Complete with a rate, required) and, for
  a practice already on it, Coding (with an optional arranged rate). A subscribed Coding practice also sees
  **Move to Complete** on its Plan page; nothing moves it otherwise. A Coding practice without a live
  subscription (in its trial, or after its plan lapsed) picks its Service tier before Subscribe: Coding,
  selected, or Complete. Checkout accepts Coding for a practice already on it, so such a practice keeps its
  20 cents unless it chooses to move; offering it Complete alone would have moved it at checkout. A
  subscription whose metadata names a tier no longer offered is never applied to the practice.
- **Moving up never switches a feature on.** A practice moved from Coding and feedback (or from Coding) to
  Complete keeps its feature switches as they were: what was on stays on, and quality measures and risk
  adjustment, off by default and off under the old tier, stay off until the practice's admin or HQ turns
  them on under Features. Switching them on unasked would add new findings to the coders' queue and new
  model work the practice did not choose; the price does not change either way. Since no tier can now be
  lowered, `adopt_tier` no longer switches checks off.
- **The database move is migration 0040**, not a one-off: it runs in the release's migrate task, inside
  the release, before the new code serves. It changes rows only: it moves every `queries` practice to
  `complete` (arranged rates untouched) and writes one `service tier changed` activity row per practice by
  Bodha (`complete, 50 cents per chart`, the before and after of the tier). It leaves the practices' tier
  check `ck_practices_service_tier_allowed` allowing `queries`. Dropping and adding a check takes an ACCESS
  EXCLUSIVE lock on `practices`, which waits behind every request and worker holding a lock on a practice
  row and stops every read of `practices` queued behind it, and a narrower check would make the release
  before this one fail wherever it still writes `queries` while both run. The model describes the check as
  it stands (`one_of("service_tier", SERVICE_TIERS)`). Narrowing it to Coding and Complete is left to a later
  migration: add the narrower check `NOT VALID` with a short lock timeout and `VALIDATE` it (which takes only
  a SHARE UPDATE EXCLUSIVE lock), once no running release writes `queries` and no practice is on it. The debt
  register cannot take this entry (the hygiene check refuses a rise in its count), so this decision is its
  record. 0040's downgrade refuses once it has moved a practice, because moving it back would undo the
  owner's price and feature decision without the practice knowing.
- **Stripe.** Prices are immutable, so the tool `tools/stripe_plans/move_to_two_plans.py` (dry run unless
  `--apply`, the key from `STRIPE_SECRET_KEY`) creates a 50 cent price on Complete's existing product and
  meter, without a lookup key. It then moves the subscriptions on the retired prices, each read again just
  before it is changed: a subscription item on the 75 cent Complete price is replaced by the new price on the
  same item (never added beside it: two items on one meter would each bill the whole usage); a subscription
  on the Coding and feedback price gets the new Complete price added beside it (a different meter, so its
  earlier charts still bill at 50 cents and nothing is lost), and its `tier` metadata becomes `complete`. A
  subscription already billing the Complete meter twice, or one Stripe refuses (the error class, code and
  request id are printed; nothing else of the error is), is held: the tool goes on with the others and lists
  every held subscription. Only when none is held does it move `bodha_chart_complete` to the new price
  (`transfer_lookup_key`), last, so the app finds it with no price id in settings or infrastructure; with
  one held it leaves the key where it was, says how to finish, and exits with 1. A later run finds the
  50 cent price it created (the active price on Complete's meter at 50 cents, keyed or not), creates
  nothing twice, retries what is left and then moves the key; once everything has moved, a run finds nothing
  to do. It archives nothing. Moving the key first, as the first version did, left every subscription not yet
  moved on a 75 cent price without the lookup key when a later update failed.
- **A price without its lookup key is still a price per chart.** Until every subscription has moved, some
  carry the 75 cent price, which loses its key when the key moves; `subscription_state` drops a price it
  cannot recognise, and `apply_subscription` ignores a subscription with no price per chart, so its
  webhooks (a failed payment, a cancellation) would be lost. The adapter therefore counts a price as one per
  chart by a `bodha_chart_` lookup key, or by `tier` metadata on a metered price or on one marked `app`
  `bodha-assure` (what the adapter writes on the prices it creates; the listed prices made by hand carry
  `tier` and a meter).
- **Charts already reported this period.** For a replaced item Stripe rates usage by the subscription's
  billing mode. Subscriptions created from this app's Stripe version are in flexible billing mode; the
  tool passes `proration_behavior=create_prorations`, so charts reported before the move are billed at the
  rate in force when they were read (75 cents) on the period-end invoice, with no invoice at the moment of
  the move, and charts after it at 50 cents, as the Terms say and as PayPal charges. A subscription still in
  classic mode bills only usage reported after the replacement, so its charts reported earlier in that period
  are not billed at all. Either way no chart is billed above the rate it was read at, and the move only
  lowers or keeps a price.
- **The app never bills a chart at another rate.** `StripeBilling` keeps the price it found per chart price
  (tier, rate, listed or arranged), refuses a price found under a lookup key whose amount is not the chart's
  rate, and refuses to add an item for a meter the subscription already bills at another price. Both
  refusals are `PriceNotReady`, a kind of `BillingUnavailable`, so checkout and a change of tier answer "try
  again". This replaces the cache per lookup key, which would have kept the 75 cent price after the key
  moved. It does not make the order of release and tool free: the release before this one still caches the
  75 cent price id it found under the lookup key and has no meter check, so a task of that release that
  sends a chart after the tool replaced a subscription's 75 cent item adds that item back beside the 50 cent
  one, and both bill every chart. The release therefore stops the worker, the only process that sends
  charts, before the old release can see a moved subscription (What follows).
- **A chart whose price is not ready waits; it is not a failed send.** A chart was given up after ten failed
  sends (50 minutes) and never billed. Counting `PriceNotReady` as a failure would give up every chart read
  while a price is not ready (the tool not run yet, or a subscription held), and those charts would never be
  billed. `chart_usage` now treats it as a third outcome, waiting: it writes no `chart_usage_sends` row,
  counts nothing toward giving up, and tries the chart again on the next run. Within a run it passes over
  that practice's other charts at the same price without asking Stripe, and pages on past waiting charts,
  so the charts behind them are still sent. A chart recorded at a listed rate the tier no longer lists
  (Complete at 75 cents read by the release before and not yet sent) can never be ready: its refusal is a
  failed send (`the listed price of this chart's rate now bills another rate`) and counts, so it is given up
  and billed less, never more. Real failures count as before. Each run logs `chart reads reported` with the
  counts `sent`, `failed`, `skipped`, `waiting` and `unsent` (no ids, nothing about a patient), as a warning
  when a chart waited or failed.
- **PayPal** already charges each chart at the rate recorded when it was read (`chart_usages.rate_cents`,
  from `chart_price` at the time), so it follows the new rates without a change.
- **Where it shows.** Checkout and the Plan page offer Complete with Enterprise as a contact card ("Custom",
  "rate arranged with Bodha", Contact sales); an Enterprise practice sees its own rate on the Enterprise
  card as its current plan, and a Coding practice sees Coding in Service tier. The month's amount on the
  Plan page and HQ's practice page adds each chart recorded for billing at the rate recorded when it was
  read, and only the other charts (a trial's, say) at the current rate; multiplying every chart by the
  current rate showed charts read at 75 cents at 50. The public pricing page and the landing teaser show the
  trial, Complete at 50 cents and Enterprise with no number. Terms 1.4: Complete is 50 cents per chart,
  Enterprise is a rate in an Order, an earlier plan keeps its rate until it moves, a change in plan or rate
  during a period charges each chart at the rate in force when it was read, and a lower price may apply
  sooner than the 30 days' notice a rise needs.

## What follows

- Release order ([DEPLOY](../DEPLOY.md#two-plans) has the commands): (1) before, `tofu apply` (the Textract
  permission, the Terms 1.4 label and the task definitions) and a dry run of the tool against the live
  account; (2) wait until every recorded chart has been sent, then scale the worker service to 0, so the old
  release reads, records and sends nothing more; (3) release (migrations 0038 to 0041; `release.sh` leaves
  the worker's desired count as it is); (4) the tool's dry run, `--apply`, and a dry run showing nothing to
  move; (5) the worker back to its usual one task, and a check that charts are sent. Between (3) and (4) card
  checkouts for Complete answer "try again"; no chart is read until (5), so none waits for the price. Release
  at a quiet hour: notes uploaded while the worker is stopped wait in the queue.
- The release before this one may still write `queries` on a practice while it serves during the restart
  (HQ or the practice choosing Coding and feedback, or a checkout for it completing), which the check allows;
  step (3) looks for such a practice and moves it the way 0040 does.
- `AGREEMENT_VERSION` in `infra/tofu/modules/app/tasks.tf` becomes `Terms 1.4, BAA 1.2`; it needs a
  `tofu apply`.
- The 75 cent Complete price keeps no lookup key and stays active; archive it by hand once no subscription
  carries it (a dry run lists none). The Coding and feedback price stays: Coding and feedback subscriptions
  keep its item, and charts read before the move are still sent to it.
- Coding and feedback subscriptions at a rate HQ arranged move on their next chart: the app adds that rate's
  Complete price and meter as it does for any arranged rate.
- Narrowing `ck_practices_service_tier_allowed` to Coding and Complete waits for a later migration (above).

Amends [0071](0071-service-tiers.md) (three tiers, lowering switches checks off), [0074](0074-per-chart-billing.md)
(three listed prices, prices kept per lookup key, every refused send counted toward giving up) and
[0087](0087-wider-screens-and-quicker-setup.md) (the Coding and feedback tier name).

## Amended 2026-12-06: the practices' tier check is narrowed (migration 0043)

The later migration the choice above left open is 0043. Production ran 0038 to 0041 in the two plans release,
with the worker stopped; 0042 and 0043 run in the follow-up release, again with the worker stopped
([DEPLOY](../DEPLOY.md#follow-up-release)).

- **What it does.** With `SET LOCAL lock_timeout = '30s'` it counts the practices on `queries` and, with
  any, stops before it changes anything, giving the count, the query that lists them and how to move them
  (the way 0040 does, then migrate again). Otherwise it adds `ck_practices_practice_tier_allowed`
  (`service_tier IN ('coding', 'complete')`) `NOT VALID`, validates it, and drops
  `ck_practices_service_tier_allowed`. Its downgrade puts the wide check back the same way (added `NOT VALID`,
  validated, then the narrow one dropped).
- **The lock.** Adding and dropping a check each take an ACCESS EXCLUSIVE lock on `practices`, and `env.py`
  runs the whole upgrade in one transaction, so that lock is held from the `ADD` until the release's
  migrations commit. 0043 is the last of them, so the lock covers only its own steps (the validation reads one
  row per practice) and the commit; 0042 before it changes `addendum_requests` without holding `practices`.
  Splitting the steps into transactions of their own would take the exclusive lock twice (for the `ADD` and
  the `DROP`) and could leave a half-done 0043 behind a failure; the 30-second timeout bounds how long the
  `ADD` waits, and holds up the reads queued behind it, when a request holds a practice row. A request that
  holds a practice row and then waits for `addendum_requests`, which 0042 holds, can end the migrate task
  with a deadlock error; the one transaction changes nothing and the release is run again (DEPLOY).
- **The release before.** The two plans release, still serving during the follow-up's restart, offers and
  writes only Coding and Complete, so the narrow check refuses none of its writes, and 0043's count answers 0
  unless a practice was put back on `queries` by hand; then 0043 stops and DEPLOY says how to move it.
- **The model** describes the narrow check: `one_of("service_tier", PRACTICE_TIERS, name="practice_tier_allowed")`
  (`models.base.one_of` takes an optional `name` for a check that is not `<column>_allowed`).
  `chart_usages.tier` keeps the stored vocabulary `SERVICE_TIERS`, since charts read on Coding and feedback
  keep that tier. `tests/api/test_two_plans_move.py` drops the narrow check inside its rolled-back
  transaction before it puts practices back on `queries`.
