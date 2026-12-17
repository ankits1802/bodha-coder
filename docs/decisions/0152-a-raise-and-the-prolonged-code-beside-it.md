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
