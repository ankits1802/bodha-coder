# 0181 A level gap counts between visit families

Date: 2026-12-23

Amends [0004](0004-routing.md).

## Context

A visit billed two or more levels too high goes to Compliance. The gap was counted within one visit family only, so
99205 on a note that supports 99212 went to a coder, while 99215 on the same note went to Compliance.

## Decision

- When the billed and the supported code are of different families, the gap is the difference between their levels of
  medical decision making (`em.levels_too_high`): 99205 is High and 99212 Straightforward, three levels.
- Two or more levels send the note to Compliance with the reason `levels_too_high`, as within a family.
- A supported code that pays more than the billed one is not too high, and stays with the coder.
- Codes without a decision-making level, such as critical care and discharge, are not compared between families.

## Consequences

- A note already waiting for a coder moves when it is placed again: after a read, an edit or a decision.
- A cleared note stays cleared while the billed and supported codes stay the same.
