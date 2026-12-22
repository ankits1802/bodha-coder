# 0167 Maternity codes that CPT ended are flagged from 2027

Date: 2026-12-22

Amends [0019](0019-ncci-edits-and-payer-rules.md).

## Context

CPT 2027 deletes 17 maternity codes, adds 12 and revises 6 (AMA, "CPT 2027 maternity care services code changes"). CMS
still prices the deleted codes in its January 2027 file and uses enforcement discretion through 31 December 2027 for
pregnancies that began in 2026, if the payer's rules are followed.

## Decision

- A deleted code with a date of service from 1 January 2027 raises `maternity_code_ended`, severity `risk`. It is
  not removed or replaced: whether it is still accepted depends on the payer.
- The fee schedule stays as CMS publishes it, new codes included.

## Consequences

- The claim can still be approved. Lift the exception when CMS drops the codes from its file.
