# 0152 A raise and the prolonged code beside it

Date: 2026-12-17

Amends [0151](0151-verified-total-time-may-raise-one-level.md).

## Context

A check of [0151](0151-verified-total-time-may-raise-one-level.md) on production, with synthetic visits, the same
day found three faults. No practice's note had been read with them.

- A raise on time held to one level gave the decision making as its reason: 99213 with a verified total of 45
  minutes read "supports 99214 because the verified decision making is None". The reason looked only for a level
  equal to the level by time, which a capped raise never is.
- A prolonged code already billed beside the lower visit was checked against the raised code. With 99214 and 99417
  billed and 70 minutes, nothing was said about 99417, and a coder who kept 99214 kept 99417 with it. 0151 covered
  only the add-ons Bodha suggests. Before 0151 the visit stayed at 99214 and 99417 was suggested for removal.
- Accepting an add-on together with the raise it needs counted as departing from Bodha.

## Decision

- The reason is the total time whenever the time reaches the suggested level and the decision making does not, the
  rule the finding's `basis` already used.
- A billed prolonged code that only the raised level supports is suggested for removal by default, with
  `detail.with_raise` (the raised code), `detail.units` (what the time gives) and a sentence saying the claim keeps
  it if the raise is accepted. `routing.claim` keeps it, with those units, when the raise is accepted, and removes
  it when the visit stays as billed. Keeping it without the raise is the coder's own choice and takes a reason.
- `override_reasons.agrees_with_bodha` counts accepting a finding with `detail.with_raise` as agreeing, like
  accepting the raise.

## Consequences

- By default no claim holds a prolonged code beside a visit that is not the top of its family.
- `VisitTime.raised_from` names the billed visit a raise starts from.

## Added the same day, before the release

A review of the change found the same fault beside the other visit changes that wait for the coder, and in the
practice's own code list.

- The rule holds for every visit change kept at the billed code by default: a raise, a better paid code of another
  family, and a visit added beside a procedure. `VisitTime.waits` says so and `VisitTime.billed` names the billed
  visit (they replace `raised_from`); `code_additions.follows_visit` replaces `follows_raise`. The stored key stays
  `detail.with_raise`.
- A billed prolonged code the billed visit already supports is judged against that visit and left alone.
- A prolonged code on the practice's list is offered only when the counted time supports it, with the units that time
  gives, and waits like any other.
- A code review's reason for changing a billed prolonged code is added to the suggestion instead of being dropped.
- The sentence on a waiting add-on says it stays off the claim unless the visit code is accepted. It had said the
  add-on goes on the claim with the raise, but the coder accepts each of the two.

## Amended 2026-12-22 by [0163](0163-visit-lines-and-timed-units.md)

Units also follow the billed visit when the coder keeps it over a change accepted by default.
