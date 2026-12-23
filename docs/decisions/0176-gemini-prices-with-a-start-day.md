# 0176 Gemini's price follows Google's list and changes on its own day

Date: 2026-12-23

## Context

Costs were stored at $0.50 a million input tokens and $3.00 a million output tokens
([0035](0035-model-spend-per-provider.md)). Google's price page lists `gemini-3.8-flash` at $0.75 and $3.75 until
31 December 2026, and at $1.50 and $7.50 from 1 January 2027. Spend shown to HQ was too low by a fifth to a third.

## Decision

- The default price is the listed one.
- A price may carry a later price and its first day (UTC). The day a cost is stored decides which one is used, with no
  release or restart on that day.
- Stored costs stay as they are. A cost is a record of what was assumed then.

## Consequences

- The alert for a note that costs more than 20 cents fires earlier, and earlier again from January.
- Spend before and after this release does not compare directly. The stored price shows which was used.
