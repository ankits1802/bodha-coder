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
  `complete`, the only tiers a practice can be on, enforced by `ck_practices_service_tier_allowed`), and
  becomes the home of `TIER_RATES_CENTS` (Coding 20, Complete 50) so the Stripe tool can read it without the
  app's settings. `service_tiers.OFFERED_TIERS` is Complete alone. Feedback for providers comes with
  Complete; Coding stays without it.
- **Who can be on what.** Checkout, a practice's own change of tier, a subscription's tier and HQ all go
  through `refuse_unoffered_tier`: a practice may take an offered tier or keep the one it is on, so Coding is
  kept, never given. HQ's Change tier offers Complete, Enterprise (Complete with a rate, required) and, for
  a practice already on it, Coding (with an optional arranged rate). A subscribed Coding practice also sees
  **Move to Complete** on its Plan page; nothing moves it otherwise. A subscription whose metadata names a
  tier no longer offered is never applied to the practice.
- **Moving up never switches a feature on.** A practice moved from Coding and feedback (or from Coding) to
  Complete keeps its feature switches as they were: what was on stays on, and quality measures and risk
  adjustment, off by default and off under the old tier, stay off until the practice's admin or HQ turns
  them on under Features. Switching them on unasked would add new findings to the coders' queue and new
  model work the practice did not choose; the price does not change either way. Since no tier can now be
  lowered, `adopt_tier` no longer switches checks off.
- **The database move is migration 0040**, not a one-off: it runs in the release's migrate task, inside
  the release, before the new code serves. It moves every `queries` practice to `complete` (arranged rates
  untouched), writes one `service tier changed` activity row per practice by Bodha (`complete, 50 cents per
  chart`, the before and after of the tier), and narrows the practices' tier check to Coding and Complete.
  Its downgrade refuses once it has moved a practice, because moving it back would undo the owner's price
  and feature decision without the practice knowing.
- **Stripe.** Prices are immutable, so the tool `tools/stripe_plans/move_to_two_plans.py` (dry run unless
  `--apply`, the key from `STRIPE_SECRET_KEY`) creates a 50 cent price on Complete's existing product and
  meter with `transfer_lookup_key`, so `bodha_chart_complete` names it and the app finds it with no price id
  in settings or infrastructure. It then lists the subscriptions on the retired prices: a subscription item
  on the 75 cent Complete price is replaced by the new price on the same item (never added beside it: two
  items on one meter would each bill the whole usage); a subscription on the Coding and feedback price gets
  the new Complete price added beside it (a different meter, so its earlier charts still bill at 50 cents and
  nothing is lost), and its `tier` metadata becomes `complete`. A subscription already billing the Complete
  meter twice is held for a person. It archives nothing, and it is idempotent: a second run finds nothing to
  do.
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
  rate (the payment service counts as unavailable, so the chart is retried), and refuses to add an item for a
  meter the subscription already bills at another price. This replaces the cache per lookup key, which would
  have kept the 75 cent price after the key moved, and it means the release and the tool can run in either
  order without a double charge.
- **PayPal** already charges each chart at the rate recorded when it was read (`chart_usages.rate_cents`,
  from `chart_price` at the time), so it follows the new rates without a change.
- **Where it shows.** Checkout and the Plan page offer Complete with Enterprise as a contact card ("Custom",
  "rate arranged with Bodha", Contact sales); an Enterprise practice sees its own rate on the Enterprise
  card as its current plan, and a Coding practice sees Coding in Service tier. The public pricing page and
  the landing teaser show the trial, Complete at 50 cents and Enterprise with no number. Terms 1.4: Complete
  is 50 cents per chart, Enterprise is a rate in an Order, an earlier plan keeps its rate until it moves, a
  change in plan or rate during a period charges each chart at the rate in force when it was read, and a
  lower price may apply sooner than the 30 days' notice a rise needs.

## What follows

- Release order: deploy (migration 0040 runs first), wait one worker run (5 minutes) so charts the old code
  recorded at 75 cents are sent before their price moves, then run the tool without `--apply`, read it, and
  run it with `--apply`. Until the tool runs, new Complete charts wait (the 50 cent price does not exist yet)
  and new card checkouts answer "try again"; a chart left waiting more than ten runs (50 minutes) is given
  up, which bills the practice less, never more.
- During the release's rolling restart the old code may still record a chart of a practice just moved from
  Coding and feedback at 75 cents; such a chart is billed at 75 cents. Release at a quiet hour.
- `AGREEMENT_VERSION` in `infra/tofu/modules/app/tasks.tf` becomes `Terms 1.4, BAA 1.2`; it needs a
  `tofu apply`.
- The 75 cent Complete price keeps no lookup key and stays active; archive it by hand once no subscription
  carries it (a dry run lists none). The Coding and feedback price stays: Coding and feedback subscriptions
  keep its item, and charts read before the move are still sent to it.
- Coding and feedback subscriptions at a rate HQ arranged move on their next chart: the app adds that rate's
  Complete price and meter as it does for any arranged rate.

Amends [0071](0071-service-tiers.md) (three tiers, lowering switches checks off), [0074](0074-per-chart-billing.md)
(three listed prices, prices kept per lookup key) and [0087](0087-wider-screens-and-quicker-setup.md) (the
Coding and feedback tier name).
